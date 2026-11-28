"""Flask application. Browser sessions isolate chat/exports without login."""
from __future__ import annotations
from collections import OrderedDict
from pathlib import Path
from hashlib import sha256
import secrets
import os
import sqlite3
from threading import RLock
import time
from urllib.parse import urlsplit
from flask import Flask, jsonify, make_response, render_template, request, g
from .analytics import Database, QueryError
from .chat import ChatService
from .exporting import workbook_bytes
from .llm import load_environment_profiles, test_connection, list_provider_models
from .settings import ModelStore


def create_app(db_path, *, models=None, testing=False, settings_path=None, vault=None):
    root = Path(__file__).resolve().parents[2]
    app = Flask(__name__, template_folder=str(root/"templates"), static_folder=str(root/"static"), static_url_path="/static")
    asset_types = {"dashboard.css":"text/css", "i18n.js":"text/javascript", "dashboard.js":"text/javascript", "settings.js":"text/javascript",
                   "brand/company-logo.jpg":"image/jpeg", "brand/favicon.jpg":"image/jpeg"}
    asset_versions = {name:sha256((root/"static"/name).read_bytes()).hexdigest()[:16] for name in asset_types}

    @app.url_defaults
    def version_static_assets(endpoint, values):
        if endpoint=="static" and values.get("filename") in asset_versions:
            values["v"] = asset_versions[values["filename"]]

    app.config.update(TESTING=testing, MAX_CONTENT_LENGTH=32_000)
    app.json.ensure_ascii = False
    app.logger.disabled = True
    db = Database(db_path)
    db.metadata()
    profile_path = settings_path or os.getenv("PRODUCTION_SETTINGS_PATH") or (Path(db_path).parent/"test-model-settings.json" if testing else root/"config/private/llm-settings.json")
    store = models if isinstance(models,ModelStore) else ModelStore(profile_path,vault=vault,initial=list(models.values()) if models is not None else load_environment_profiles())
    chat = ChatService(db, store)
    sessions, sessions_lock = OrderedDict(), RLock()
    app.extensions.update(production_db=db, production_sessions=sessions, production_chat=chat,production_models=store)

    def remember(result):
        token = secrets.token_urlsafe(20)
        with g.state["lock"]:
            g.state["results"][token] = result
            while len(g.state["results"])>12:
                g.state["results"].popitem(last=False)
        return token

    def body():
        value = request.get_json(silent=True)
        if not isinstance(value,dict):
            raise QueryError("請傳送 JSON 物件。")
        return value

    @app.before_request
    def guard():
        host = urlsplit("http://"+request.host)
        if host.hostname not in {"127.0.0.1","localhost"} or host.username or host.password:
            return jsonify(error="主機名稱不允許；此版本僅供本機使用。"),403
        # Public UI files contain no company data or credentials. Browser Origin
        # handling must not turn an asset request into a JSON error response.
        # These requests also must not create/overwrite application sessions.
        if request.method in {"GET","HEAD"} and request.endpoint in {"static","favicon"}:
            return None
        origin = request.headers.get("Origin")
        fetch_site = request.headers.get("Sec-Fetch-Site")
        csrf_token = request.headers.get("X-CSRF-Token", "")
        now = time.monotonic()
        with sessions_lock:
            for key in list(sessions):
                if now-sessions[key]["touched"]>3600:
                    del sessions[key]
            sid = request.cookies.get("production_sid")
            existing = sessions.get(sid)
            csrf_valid = bool(existing and csrf_token.isascii() and secrets.compare_digest(csrf_token,existing["csrf"]))
            # Some local browser requests omit the port from Origin. Neither
            # that header nor an opaque Origin grants access on its own.
            # Only the same scheme/hostname without any explicit port qualifies;
            # other hosts and explicitly different ports remain rejected.
            omitted_port_origin = origin==f"{request.scheme}://{host.hostname}"
            verified_same_origin_api = ((origin=="null" or omitted_port_origin)
                                        and fetch_site=="same-origin"
                                        and request.path.startswith("/api/") and csrf_valid)
            if origin and origin != request.host_url.rstrip("/") and not verified_same_origin_api:
                origin_kind = "不透明" if origin=="null" else "不符"
                site_kind = fetch_site if fetch_site in {"same-origin","same-site","cross-site","none"} else ("未提供" if fetch_site is None else "其他")
                return jsonify(error=f"拒絕跨來源要求（Origin：{origin_kind}；Fetch-Site：{site_kind}）。",code="origin_rejected"),403
            if sid not in sessions:
                sid = secrets.token_urlsafe(32)
                sessions[sid] = {"csrf":secrets.token_urlsafe(32), "history":[], "pending":None,
                                 "results":OrderedDict(), "touched":now, "lock":RLock()}
            state = sessions[sid]
            state["touched"] = now
            sessions.move_to_end(sid)
            while len(sessions)>64:
                sessions.popitem(last=False)
        g.sid, g.state = sid, state
        if request.method=="POST" and not (csrf_token.isascii() and secrets.compare_digest(csrf_token,state["csrf"])):
            return jsonify(error="頁面已過期，請重新整理後再試。"),403

    @app.after_request
    def headers(response):
        response.headers["X-Production-Build"] = "2026.10.26-brand-1"
        # Windows file associations may override Python's MIME defaults. Keep
        # strict browser MIME checks enabled and declare our known assets.
        if request.endpoint=="static" and response.status_code in {200,304}:
            content_type = asset_types.get((request.view_args or {}).get("filename"))
            if content_type:
                response.headers["Content-Type"] = content_type+"; charset=utf-8"
        if hasattr(g,"sid"):
            response.set_cookie("production_sid",g.sid,httponly=True,samesite="Strict",max_age=3600)
        response.headers.update({"Cache-Control":"no-store", "X-Content-Type-Options":"nosniff", "X-Frame-Options":"DENY",
                                 "Referrer-Policy":"same-origin",
                                 "Content-Security-Policy":"default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data: blob:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"})
        return response

    @app.errorhandler(QueryError)
    def query_error(error):
        return jsonify(error=str(error), choices=error.choices),400

    @app.errorhandler(sqlite3.Error)
    @app.errorhandler(OSError)
    def source_error(error):
        return jsonify(error="來源讀取失敗：請完成 DB 覆蓋、確認欄位相容及快照穩定後重試。"),400

    @app.errorhandler(413)
    def too_large(error):
        return jsonify(error="要求過大。"),413

    @app.route("/")
    @app.route("/engineering")
    def index():
        return render_template("index.html", csrf=g.state["csrf"], engineering=request.path=="/engineering")

    @app.get("/favicon.ico")
    def favicon():
        response = app.send_static_file("brand/favicon.jpg")
        response.headers["Content-Type"] = "image/jpeg"
        return response

    @app.get("/api/metadata")
    def metadata():
        return jsonify(db.metadata())

    @app.get("/api/models")
    def models_view():
        public=store.public()
        return jsonify(models=public["profiles"],default_id=public["default_id"])

    @app.get("/api/settings/models")
    def model_settings():
        return jsonify(store.public())

    @app.post("/api/settings/models/save")
    def save_model():
        return jsonify(store.save(body()))

    @app.post("/api/settings/models/delete")
    def delete_model():
        data=body()
        if set(data)!={"id"} or not isinstance(data["id"],str):
            raise QueryError("模型設定 ID 不合法。")
        return jsonify(store.delete(data["id"]))

    @app.post("/api/settings/models/test")
    def probe_model():
        data=body()
        if set(data)!={"id"} or not isinstance(data["id"],str):
            raise QueryError("請先儲存模型設定。")
        return jsonify(test_connection(store.get(data["id"])))

    @app.post("/api/settings/models/list")
    def provider_models():
        data=body()
        if set(data)=={"id"} and isinstance(data["id"],str):
            config=store.get(data["id"])
        else:
            config=store.discovery_config(data)
        return jsonify(list_provider_models(config))

    @app.post("/api/refresh")
    def refresh():
        meta = db.metadata(force=True)
        with g.state["lock"]:
            g.state.update(history=[],pending=None,version=meta["source"]["sha256"])
            g.state["results"].clear()
        return jsonify(meta)

    @app.post("/api/report")
    def report():
        data = body()
        if set(data)-{"filters","version"} or not isinstance(data.get("filters",{}),dict):
            raise QueryError("報表參數不合法。")
        result = db.analyze(data.get("filters",{}), data.get("version"))
        return jsonify(result=result, export_id=remember(result))

    @app.post("/api/chat")
    def chat_view():
        data = body()
        if set(data)-{"question","model","choice","confirm","send","outbound_id","reviewed","private_terms"}:
            raise QueryError("聊天參數不合法。")
        for flag in ("confirm","send","reviewed"):
            if flag in data and type(data[flag]) is not bool:
                raise QueryError("確認參數不合法。")
        if "model" in data and not isinstance(data["model"],str):
            raise QueryError("模型參數不合法。")
        if "outbound_id" in data and (not isinstance(data["outbound_id"],str) or len(data["outbound_id"])>100):
            raise QueryError("外送預覽識別碼不合法。")
        with g.state["lock"]:
            reply = chat.ask(g.state, data.get("question",""), data.get("model"), data.get("choice"), data.get("confirm",False),
                             send=data.get("send",False),outbound_id=data.get("outbound_id"),reviewed=data.get("reviewed",False),private_terms=data.get("private_terms"))
            if reply["status"]=="ok":
                reply["export_id"] = remember(reply["result"])
        return jsonify(reply)

    @app.post("/api/chat/reset")
    def reset():
        with g.state["lock"]:
            g.state.update(history=[],pending=None)
        return jsonify(status="ok")

    @app.get("/api/export/<token>.xlsx")
    def export(token):
        with g.state["lock"]:
            result = g.state["results"].get(token)
        if result is None:
            raise QueryError("下載已過期或不屬於此瀏覽器，請重新查詢。")
        if db.version()!=result["source"]["sha256"]:
            raise QueryError("DB 已更新，舊下載已失效；請重新查詢。")
        data = workbook_bytes(result)
        if db.version()!=result["source"]["sha256"]:
            raise QueryError("匯出期間 DB 已更新，請重查。")
        response = make_response(data)
        response.headers["Content-Type"] = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        response.headers["Content-Disposition"] = 'attachment; filename="production-report.xlsx"'
        return response

    return app

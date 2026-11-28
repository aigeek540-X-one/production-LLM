"""Versioned, parameterized analysis. No model SQL or source writes."""
from __future__ import annotations

from contextlib import contextmanager
from calendar import monthrange
from datetime import date, timedelta
from pathlib import Path
from threading import RLock
import time

from .core import connect_readonly, fingerprint

REQUIRED = "date,week_label,customer,model,spec,line_name,shift,qty"
FILTERS = {"customer": "customer", "model": "model", "spec": "COALESCE(spec,'')",
           "line": "line_name", "shift": "shift", "source_week": "week_label"}
MAX_GROUPS = 2000


class QueryError(ValueError):
    def __init__(self, message, choices=None):
        super().__init__(message)
        self.choices = choices or []


def iso_date(value):
    if not isinstance(value, str):
        raise QueryError("日期必須為 YYYY-MM-DD。")
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        raise QueryError("日期必須為 YYYY-MM-DD。") from None
    if parsed.isoformat() != value:
        raise QueryError("日期必須為 YYYY-MM-DD。")
    return parsed


def latest_periods(value):
    """Calendar periods anchored to the source's latest valid date, not today."""
    latest=iso_date(value)
    week_start=latest-timedelta(days=latest.weekday())
    quarter_month=(latest.month-1)//3*3+1
    iso=latest.isocalendar()
    periods={
        "day":(latest,latest,f"最新天 · {latest.isoformat()}"),
        "week":(week_start,week_start+timedelta(days=6),f"最新週 · {iso.year}-W{iso.week:02d}"),
        "month":(latest.replace(day=1),latest.replace(day=monthrange(latest.year,latest.month)[1]),f"最新月 · {latest.year}-{latest.month:02d}"),
        "quarter":(date(latest.year,quarter_month,1),date(latest.year,quarter_month+2,monthrange(latest.year,quarter_month+2)[1]),f"最新季 · {latest.year} Q{(latest.month-1)//3+1}"),
    }
    return {key:{"start":start.isoformat(),"end":end.isoformat(),"label":label} for key,(start,end,label) in periods.items()}


class Database:
    def __init__(self, path):
        self.path = Path(path).expanduser().resolve()
        self.lock = RLock()
        self._metadata = None

    def version(self):
        if not self.path.is_file():
            raise QueryError("找不到來源 DB，請設定 --db 或 PRODUCTION_DB_PATH。")
        if any(Path(str(self.path) + s).exists() for s in ("-wal", "-journal")):
            raise QueryError("來源尚有 WAL/journal，請提供已完成交易的完整快照。")
        return fingerprint(self.path)

    @contextmanager
    def read(self, expected=None):
        before = self.version()
        if expected and expected != before:
            raise QueryError("DB 版本已更新，請按「更新 DB」後重新查詢。")
        con = connect_readonly(self.path)
        deadline = time.monotonic() + 15
        con.set_progress_handler(lambda: int(time.monotonic() > deadline), 10000)
        try:
            con.execute(f"SELECT {REQUIRED} FROM daily_production LIMIT 0")
            yield con, before
        finally:
            con.close()
        if self.version() != before:
            raise QueryError("DB 讀取期間已變動，請完成覆蓋後按「更新 DB」重試。")

    def metadata(self, force=False):
        with self.lock:
            version = self.version()
            if not force and self._metadata and self._metadata["source"]["sha256"] == version:
                return self._metadata
            with self.read(version) as (con, version):
                dates = [r[0] for r in con.execute("SELECT DISTINCT date FROM daily_production ORDER BY date")]
                valid, invalid = [], 0
                for value in dates:
                    try:
                        valid.append(iso_date(value).isoformat())
                    except QueryError:
                        invalid += 1
                if not valid:
                    raise QueryError("DB 沒有可使用的 ISO 日期。")
                bad_qty = con.execute("SELECT COUNT(*) FROM daily_production WHERE qty IS NOT NULL AND (typeof(qty) NOT IN ('integer','real') OR qty != CAST(qty AS INTEGER))").fetchone()[0]
                if bad_qty:
                    raise QueryError("數量包含非整數或非數字，請先由來源端確認；本系統不改寫 DB。")
                catalogs = {}
                for key in ("customer", "line", "shift", "source_week"):
                    col = FILTERS[key]
                    catalogs[key] = [r[0] for r in con.execute(f"SELECT DISTINCT {col} FROM daily_production WHERE {col} IS NOT NULL ORDER BY {col}")]
                products = [{"model": r[0], "spec": r[1]} for r in con.execute("SELECT DISTINCT model,COALESCE(spec,'') FROM daily_production WHERE model IS NOT NULL ORDER BY model,COALESCE(spec,'')")]
                rows = con.execute("SELECT COUNT(*) FROM daily_production").fetchone()[0]
                source_weeks = [{"label": r[0], "start": r[1], "end": r[2]} for r in con.execute("SELECT week_label,MIN(date),MAX(date) FROM daily_production GROUP BY week_label ORDER BY MIN(date)")]
            weeks = sorted({f"{date.fromisoformat(d).isocalendar().year}-W{date.fromisoformat(d).isocalendar().week:02d}" for d in valid})
            result = {"source": {"filename": self.path.name, "sha256": version}, "start": valid[0], "end": valid[-1],
                      "dates": valid, "years": sorted({int(d[:4]) for d in valid}), "iso_weeks": weeks,
                      "months": sorted({d[:7] for d in valid}), "latest_date":valid[-1], "latest_periods":latest_periods(valid[-1]),
                      "source_weeks": source_weeks, "catalogs": catalogs, "products": products,
                      "rows": rows, "invalid_date_values": invalid, "metric": "實際完成量", "unit": "件"}
            self._metadata = result
            return result

    def normalize(self, query, meta=None):
        meta = meta or self.metadata()
        if not isinstance(query, dict) or set(query) - {"start", "end", *FILTERS}:
            raise QueryError("查詢含未知參數。")
        q = {k: v for k, v in query.items() if v is not None}
        for k, v in q.items():
            if not isinstance(v, str) or len(v) > 300:
                raise QueryError("查詢參數格式不合法。")
        q.setdefault("start", meta["start"])
        q.setdefault("end", meta["end"])
        if iso_date(q["start"]) > iso_date(q["end"]):
            raise QueryError("開始日期不可晚於結束日期。")
        if ("model" in q) != ("spec" in q):
            if "model" in q:
                options = [{"field": "spec", "value": p["spec"], "label": p["spec"] or "（空規格）"} for p in meta["products"] if p["model"] == q["model"]]
                if len(options) == 1:
                    q["spec"] = options[0]["value"]
                else:
                    raise QueryError("請選擇這個型號的精確規格。", options[:30])
            else:
                raise QueryError("規格必須搭配型號。")
        for key in ("customer", "line", "shift", "source_week"):
            if key in q and q[key] not in meta["catalogs"][key]:
                value = q[key]
                options = [x for x in meta["catalogs"][key] if value.casefold() in x.casefold()]
                raise QueryError(f"找不到精確的{ {'customer':'客戶','line':'產線','shift':'班別','source_week':'來源週別'}[key]}，請確認名稱。",
                                 [{"field": key, "value": x, "label": x} for x in options[:30]])
        if "model" in q and {"model": q["model"], "spec": q["spec"]} not in meta["products"]:
            raise QueryError("找不到精確型號＋規格；請從產品選單確認。")
        return q

    def analyze(self, query, expected=None):
        meta = self.metadata()
        version = meta["source"]["sha256"]
        if expected and expected != version:
            raise QueryError("DB 版本已更新，請更新畫面後重查。")
        q = self.normalize(query, meta)
        where = ["date>=?", "date<=?"]
        args = [q["start"], q["end"]]
        for key, col in FILTERS.items():
            if key in q:
                where.append(f"{col}=?")
                args.append(q[key])
        condition = " AND ".join(where)
        with self.read(version) as (con, _):
            stats = con.execute("SELECT COUNT(*),COALESCE(SUM(CASE WHEN qty>0 THEN qty ELSE 0 END),0),COALESCE(SUM(qty=0),0),COALESCE(SUM(qty<0),0),COALESCE(SUM(qty IS NULL),0) FROM daily_production WHERE " + condition, args).fetchone()
            def groups(columns, names, order=None):
                sql = f"SELECT {columns},SUM(qty) FROM daily_production WHERE {condition} AND qty>0 GROUP BY {columns} ORDER BY {order or 'SUM(qty) DESC'} LIMIT {MAX_GROUPS+1}"
                rows = con.execute(sql, args).fetchall()
                if len(rows) > MAX_GROUPS:
                    raise QueryError("結果群組過多，請縮小日期或篩選範圍；不提供截斷的總表。")
                return [dict(zip([*names, "qty"], r)) for r in rows]
            daily = groups("date,shift", ["date", "shift"], "date,shift")
            lines = groups("line_name,shift", ["line", "shift"])
            customers = groups("customer", ["customer"])
            products = groups("model,COALESCE(spec,'')", ["model", "spec"])
            customer_products = groups("customer,model,COALESCE(spec,'')", ["customer", "model", "spec"])
            heatmap = groups("line_name,date", ["line", "date"], "line_name,date")
            shifts = groups("shift", ["shift"])
            drill = con.execute("SELECT date,customer,model,COALESCE(spec,''),line_name,shift,qty FROM daily_production WHERE " + condition + " AND qty>0 ORDER BY date,line_name,shift,customer,model LIMIT 501", args).fetchall()
        actual_dates = set(meta["dates"])
        # Coverage describes source dates, never infers whether a zero day is complete.
        start, end = iso_date(q["start"]), iso_date(q["end"])
        span = (end-start).days + 1
        present = sum(q["start"] <= d <= q["end"] for d in actual_dates)
        warnings = []
        if present < span:
            warnings.append(f"期間共 {span} 天，來源僅涵蓋 {present} 天；缺日期不視為零產量。")
        if stats[2]:
            warnings.append("零量可能為模板列；不據此判定停機或停產。")
        if stats[3] or stats[4]:
            warnings.append("負數／空值尚未確認語意，已排除並列示筆數。")
        if meta["invalid_date_values"]:
            warnings.append("來源含無效日期，已排除；請由來源端檢查。")
        if not stats[1]:
            warnings.append("此範圍無符合條件的正量資料；不代表沒有訂單或其他生產紀錄。")
        previous, swings = {}, []
        for row in sorted(heatmap, key=lambda r: (r["line"] or "", r["date"])):
            old = previous.get(row["line"])
            if old and (iso_date(row["date"])-iso_date(old["date"])).days==1 and old["qty"]>0:
                swings.append({"line":row["line"], "date":row["date"], "previous_date":old["date"],
                               "previous_qty":old["qty"], "qty":row["qty"], "change_pct":round((row["qty"]-old["qty"])*100/old["qty"],2)})
            previous[row["line"]] = row
        positive_dates = {r["date"] for r in daily}
        no_positive_dates = sorted(d for d in actual_dates if q["start"]<=d<=q["end"] and d not in positive_dates)
        active_lines = {r["line"] for r in lines}
        pairs = {(r["line"],r["date"]) for r in heatmap}
        missing_line_dates = [{"line":line,"date":day} for line in sorted(active_lines,key=lambda x:x or "")
                              for day in sorted(actual_dates) if q["start"]<=day<=q["end"] and (line,day) not in pairs]
        for row in shifts:
            row["share_pct"] = round(row["qty"]*100/stats[1],2) if stats[1] else 0
        return {"metric": "實際完成量", "unit": "件", "filters": q, "source": meta["source"],
                "total_qty": int(stats[1]), "matched_rows": stats[0], "zero_rows": stats[2], "negative_rows": stats[3], "null_qty_rows": stats[4],
                "model_count": len({p["model"] for p in products}), "product_count": len(products), "customer_count": len(customers),
                "line_count": len({r["line"] for r in lines}), "coverage": {"requested_days": span, "available_days": present},
                "daily": daily, "lines": lines, "customers": customers, "products": products, "customer_products": customer_products,
                "heatmap": heatmap, "shifts": shifts, "warnings": warnings,
                "signals":{"swings":swings,"no_positive_dates":no_positive_dates,"missing_line_dates":missing_line_dates},
                "details": [dict(zip(["date", "customer", "model", "spec", "line", "shift", "qty"], r)) for r in drill[:500]],
                "details_truncated": len(drill)>500}

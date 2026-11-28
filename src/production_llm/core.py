"""Controlled analytics over a stable read-only SQLite snapshot."""
import hashlib
import sqlite3
from datetime import date
from pathlib import Path

ALLOWED = {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION}
BLOCKED_FUNCTIONS = {"load_extension", "readfile", "writefile", "fts3_tokenizer"}

def authorize(action, first, second, database, source):
    if action == sqlite3.SQLITE_FUNCTION and (second or first or "").lower() in BLOCKED_FUNCTIONS:
        return sqlite3.SQLITE_DENY
    if action == sqlite3.SQLITE_READ and first != "daily_production":
        return sqlite3.SQLITE_DENY
    return sqlite3.SQLITE_OK if action in ALLOWED else sqlite3.SQLITE_DENY

def connect_readonly(path):
    path = Path(path).expanduser().resolve()
    if not path.is_file():
        raise FileNotFoundError("找不到來源 DB，請設定 --db 或 PRODUCTION_DB_PATH。")
    con = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)
    con.execute("PRAGMA query_only=ON")
    con.execute("PRAGMA trusted_schema=OFF")
    con.enable_load_extension(False)
    con.set_authorizer(authorize)
    return con

def fingerprint(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()

def summary(path, start, end, model=None, spec=None):
    for value in (start, end):
        if date.fromisoformat(value).isoformat() != value:
            raise ValueError("日期必須是 YYYY-MM-DD。")
    if start > end:
        raise ValueError("開始日期不可晚於結束日期。")
    if (model is None) != (spec is None):
        raise ValueError("model 與 spec 必須同時提供；spec 允許空字串。")
    path = Path(path).expanduser().resolve()
    if not path.is_file():
        raise FileNotFoundError("找不到來源 DB，請設定 --db 或 PRODUCTION_DB_PATH。")
    if any(Path(str(path) + suffix).exists() for suffix in ("-wal", "-journal")):
        raise ValueError("請使用已完成交易且無 WAL/journal 的穩定來源快照。")
    version = fingerprint(path)
    where = "date >= ? AND date <= ?"
    args = [start, end]
    if model is not None:
        where += " AND model = ? AND COALESCE(spec, '') = ?"
        args.extend([model, spec])
    con = connect_readonly(path)
    import time
    deadline = time.monotonic() + 5
    con.set_progress_handler(lambda: int(time.monotonic() > deadline), 10000)
    try:
        con.execute("SELECT date, model, spec, line_name, qty FROM daily_production LIMIT 0")
        stats = con.execute("SELECT COUNT(*), COALESCE(SUM(CASE WHEN qty>0 THEN qty ELSE 0 END),0), COALESCE(SUM(qty=0),0), COALESCE(SUM(qty<0),0), COALESCE(SUM(qty IS NULL),0) FROM daily_production WHERE " + where, args).fetchone()
        daily = con.execute("SELECT date, SUM(qty) FROM daily_production WHERE " + where + " AND qty>0 GROUP BY date ORDER BY date LIMIT 1001", args).fetchall()
        lines = con.execute("SELECT line_name, SUM(qty) FROM daily_production WHERE " + where + " AND qty>0 GROUP BY line_name ORDER BY line_name LIMIT 1001", args).fetchall()
        if len(daily)>1000 or len(lines)>1000:
            raise ValueError("群組過多，請縮小日期範圍。")
    finally:
        con.close()
    if fingerprint(path) != version:
        raise ValueError("來源讀取期間已變動，請更新穩定快照後重試。")
    return {"metric":"實際完成量", "unit":"件", "start":start, "end":end,
            "filters":{"model":model,"spec":spec}, "matched_rows":stats[0], "positive_qty":stats[1],
            "zero_rows":stats[2], "negative_rows":stats[3], "null_qty_rows":stats[4],
            "daily":[{"date":d,"qty":q} for d,q in daily],
            "lines":[{"line":l,"qty":q} for l,q in lines],
            "source":{"filename":path.name,"sha256":version},
            "warnings":["ORDER_STATUS_UNAVAILABLE"] + (["NO_POSITIVE_DATA"] if not daily else [])}

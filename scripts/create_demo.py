"""Generate synthetic data only; never accept a raw DB destination."""
import sqlite3
from pathlib import Path
root = Path(__file__).resolve().parents[1]
path = root / "data/demo/synthetic.db"
path.parent.mkdir(parents=True, exist_ok=True)
if path.exists():
    raise SystemExit("示範檔已存在；不覆寫。")
with sqlite3.connect(path) as con:
    con.execute("CREATE TABLE daily_production(date TEXT,week_label TEXT,customer TEXT,model TEXT,spec TEXT,line_name TEXT,shift TEXT,qty INTEGER)")
    from datetime import date, timedelta
    import random
    rng = random.Random(26)
    rows = []
    for offset in range(35):
        day = date(2026,8,3)+timedelta(days=offset)
        for line in range(1,7):
            for shift in ('白','夜'):
                customer = ['DEMO-ALPHA','DEMO-BETA','DEMO-GAMMA'][(line+offset)%3]
                model = f'DEMO-P{(line+offset)%5+1:02d}'
                qty = rng.randint(180,1800) if day.weekday()<5 else rng.choice([0,0,300])
                rows.append((day.isoformat(),f'2026來源週{day.isocalendar().week}',customer,model,['S1','S2'][offset%2],f'DEMO-L{line:02d}',shift,qty))
    con.executemany('INSERT INTO daily_production VALUES(?,?,?,?,?,?,?,?)',rows)
print("已建立合成示範資料：data/demo/synthetic.db")

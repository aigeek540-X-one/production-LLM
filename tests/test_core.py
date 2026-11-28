from contextlib import closing
import hashlib
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from production_llm.core import connect_readonly, summary

class CoreTests(unittest.TestCase):
    def setUp(self):
        test_root = Path(__file__).resolve().parents[1] / "outputs"
        test_root.mkdir(exist_ok=True)
        self.tmp = tempfile.TemporaryDirectory(dir=test_root)
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "synthetic.db"
        with closing(sqlite3.connect(self.path)) as c:
            c.execute("CREATE TABLE daily_production(date TEXT,model TEXT,spec TEXT,line_name TEXT,qty INTEGER)")
            c.executemany("INSERT INTO daily_production VALUES(?,?,?,?,?)", [("2026-06-22","DEMO","S1","A",10),("2026-06-23","DEMO",None,"B",20),("2026-06-23","DEMO-X","S1","A",30),("2026-06-23","DEMO","S1","A",0),("2026-06-23","DEMO","S1","A",-2),("2026-06-23","DEMO","S1","A",None)])
            c.commit()
    def query(self, **kw):
        return summary(self.path,"2026-06-22","2026-06-28",**kw)
    def test_totals_and_conservation(self):
        d=self.query()
        self.assertEqual(d['positive_qty'],60)
        self.assertEqual(sum(r['qty'] for r in d['daily']),60)
        self.assertEqual(sum(r['qty'] for r in d['lines']),60)
        self.assertEqual((d['zero_rows'],d['negative_rows'],d['null_qty_rows']),(1,1,1))
    def test_product_exact_and_null_spec(self):
        self.assertEqual(self.query(model='DEMO',spec='S1')['positive_qty'],10)
        self.assertEqual(self.query(model='DEMO',spec='')['positive_qty'],20)
        self.assertEqual(self.query(model="' OR 1=1 --",spec='')['positive_qty'],0)
    def test_invalid_filters(self):
        with self.assertRaises(ValueError): self.query(model='DEMO')
        with self.assertRaises(ValueError): summary(self.path,'20260622','2026-06-28')
        with self.assertRaises(ValueError): summary(self.path,'2026-06-29','2026-06-28')
    def test_readonly_and_unchanged(self):
        before=hashlib.sha256(self.path.read_bytes()).hexdigest()
        c=connect_readonly(self.path)
        try:
            for sql in ['DELETE FROM daily_production','DROP TABLE daily_production',"ATTACH DATABASE ':memory:' AS other","SELECT load_extension('fake')"]:
                with self.assertRaises(sqlite3.DatabaseError): c.execute(sql)
        finally: c.close()
        self.query()
        self.assertEqual(before,hashlib.sha256(self.path.read_bytes()).hexdigest())
    def test_missing_and_schema(self):
        with self.assertRaises(FileNotFoundError): summary(self.path.parent/'missing.db','2026-06-22','2026-06-28')
        with closing(sqlite3.connect(self.path)) as c:
            c.execute('DROP TABLE daily_production')
            c.commit()
        with self.assertRaises(sqlite3.DatabaseError): self.query()
    def test_empty(self):
        d=summary(self.path,'2027-01-01','2027-01-02')
        self.assertEqual(d['positive_qty'],0)
        self.assertIn('NO_POSITIVE_DATA',d['warnings'])
    def test_unstable_snapshot(self):
        Path(str(self.path)+'-wal').touch()
        with self.assertRaises(ValueError): self.query()

if __name__=='__main__': unittest.main()

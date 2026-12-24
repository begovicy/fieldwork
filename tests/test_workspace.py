import csv
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
import zipfile
from fieldwork.workspace import Workspace
from fieldwork.demo import load_demo

class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/"workspace.sqlite3"
        self.ws=Workspace(self.path)
        self.raw=b'id,name,amount\n001,A,2.5\n002,B,4\n003,,\n'
    def load(self):return self.ws.import_csv("records",self.raw,True)
    def test_text_default(self):
        self.ws.import_csv("records",self.raw)
        self.assertEqual(self.ws.query("SELECT id,amount FROM records ORDER BY id")["rows"][0],["001","2.5"])
    def test_inference(self):
        self.load()
        self.assertEqual(self.ws.query("SELECT id,amount FROM records ORDER BY id")["rows"],[["001",2.5],["002",4.0],["003",None]])
    def test_profile(self):
        self.load()
        p=self.ws.profile("records")
        self.assertEqual(p["columns"][2]["missing"],1)
        self.assertAlmostEqual(p["columns"][2]["mean"],3.25)
    def test_atomic_reject(self):
        with self.assertRaises(ValueError):self.ws.import_csv("broken",b"a,b\n1,2\n3\n")
        self.assertEqual(self.ws.datasets(),[])
    def test_no_replace(self):
        self.load()
        with self.assertRaises(ValueError):self.ws.import_csv("RECORDS",b"x\n1\n")
        self.assertEqual(self.ws.datasets()[0]["sha256"],hashlib.sha256(self.raw).hexdigest())
    def test_deny_operations(self):
        self.load()
        for q in ("DELETE FROM records","ATTACH DATABASE ':memory:' AS x","PRAGMA database_list","SELECT raw FROM fw_datasets","SELECT * FROM sqlite_master","SELECT load_extension('x')","SELECT 1; SELECT 2","CREATE TABLE evil(x)"):
            with self.subTest(q=q),self.assertRaises(ValueError):self.ws.query(q)
        self.assertEqual(len(self.ws.query("SELECT * FROM records")["rows"]),3)
    def test_legacy_sqlite_warning_is_rejected(self):
        import sqlite3
        from unittest.mock import patch
        class LegacyConnection(sqlite3.Connection):
            def execute(self,sql,*args,**kwargs):
                if sql=="SELECT 1; SELECT 2":
                    raise sqlite3.Warning("You can only execute one statement at a time.")
                return super().execute(sql,*args,**kwargs)
        self.load()
        with patch.object(self.ws,"connect",side_effect=lambda:sqlite3.connect(self.path,factory=LegacyConnection)):
            with self.assertRaisesRegex(ValueError,"Query rejected"):
                self.ws.query("SELECT 1; SELECT 2")
            self.assertEqual(len(self.ws.query("SELECT * FROM records")["rows"]),3)
    def test_joins_and_cte(self):
        self.load()
        self.ws.import_csv("mapping",b"id,category\n001,one\n002,two\n",True)
        r=self.ws.query("WITH valid AS (SELECT * FROM records WHERE amount IS NOT NULL) SELECT category,sum(amount) FROM valid JOIN mapping USING(id) GROUP BY category ORDER BY category")
        self.assertEqual(r["rows"],[["one",2.5],["two",4.0]])
        self.assertEqual({d["name"] for d in r["datasets"]},{"records","mapping"})
    def test_row_limit(self):
        self.load();r=self.ws.query("SELECT * FROM records",limit=2)
        self.assertEqual(len(r["rows"]),2);self.assertTrue(r["truncated"])
    def test_persistent_queries(self):
        self.ws.save_query("report","SELECT 1")
        self.assertEqual(Workspace(self.path).queries(),[{"name":"report","sql":"SELECT 1"}])
    def test_export_integrity(self):
        self.load()
        for include in (False,True):
            with zipfile.ZipFile(io.BytesIO(self.ws.bundle("SELECT * FROM records ORDER BY id",include))) as z:
                m=json.loads(z.read("manifest.json"))
                self.assertEqual(m["row_count"],3)
                self.assertEqual("sources/records.csv" in z.namelist(),include)
                for name,sha in m["sha256"].items():
                    self.assertEqual(hashlib.sha256(z.read(name)).hexdigest(),sha)
                if include:self.assertEqual(z.read("sources/records.csv"),self.raw)
    def test_formula_escape(self):
        self.ws.import_csv("formulas",b"value\n=1+1\n@SUM(A1)\n")
        with zipfile.ZipFile(io.BytesIO(self.ws.bundle("SELECT value FROM formulas"))) as z:
            self.assertIn(b"'=1+1",z.read("result.csv"))
            self.assertEqual(json.loads(z.read("result.json"))["rows"][0][0],"=1+1")
    def test_reserved_and_duplicate_columns(self):
        for raw in (b"A,a\n1,2\n",b"rowid\n1\n",b"a,\n1,2\n",b'a\n"unterminated'):
            with self.subTest(raw=raw),self.assertRaises((ValueError,csv.Error)):self.ws.import_csv("broken",raw)
    def test_demo(self):
        q=load_demo(self.ws);self.assertEqual(len(self.ws.query(q)["rows"]),4)
    def test_large_integer_text(self):
        self.ws.import_csv("numbers",b"id\n9223372036854775808\n",True)
        self.assertEqual(self.ws.query("SELECT id FROM numbers")["rows"],[["9223372036854775808"]])
    def test_large_integer_result(self):
        self.assertEqual(self.ws.query("SELECT 9223372036854775807")["rows"],[[{"integer":"9223372036854775807"}]])

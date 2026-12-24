import unittest, tempfile, json
from pathlib import Path
from fieldwork.assistant import compile_plan, propose
from fieldwork.workspace import Workspace
class AssistantTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.w=Workspace(Path(self.tmp.name)/"test.db")
        self.w.import_csv("sales",b"region,amount\nA,10\nB,5\nA,8\n",True)
        self.ds=self.w.datasets()
        self.plan={"table":"sales","group":"region","metric":"sum","column":"amount","filters":[],"order":"highest","limit":10}
    def test_grouped_sum(self):
        self.assertEqual(self.w.query(compile_plan(self.plan,self.ds))["rows"],[["A",18],["B",5]])
    def test_injection_is_literal(self):
        self.plan["filters"]=[{"column":"region","op":"eq","value":"A' OR 1=1 --"}]
        self.assertEqual(self.w.query(compile_plan(self.plan,self.ds))["rows"],[])
        self.assertEqual(self.w.query("SELECT count(*) FROM sales")["rows"],[[3]])
    def test_count_and_metadata_denial(self):
        self.plan.update(group=None,metric="count",column=None)
        self.assertEqual(self.w.query(compile_plan(self.plan,self.ds))["rows"],[[3]])
        with self.assertRaises(ValueError):self.w.query("SELECT count(*) FROM fw_datasets")
    def test_rejections(self):
        for patch in [{"table":"fw_datasets"},{"group":"bad"},{"metric":"delete"},{"limit":True},{"column":"region"},{"sql":"DROP TABLE sales"},{"filters":[{"column":"amount","op":"eq","value":"3"}]}]:
            with self.subTest(patch=patch),self.assertRaises(ValueError):
                compile_plan({**self.plan,**patch},self.ds)
    def test_model_only_metadata(self):
        def send(body):
            self.assertNotIn("A,10",body["prompt"])
            self.assertIn("amount",body["prompt"])
            return {"done":True,"response":json.dumps(self.plan)}
        self.assertEqual(propose("Sum amount by region",self.ds,send)["sql"],compile_plan(self.plan,self.ds))
    def test_reject_untrusted_model_response(self):
        for raw in ['{"unsupported":true}','{"table":"sales","table":"bad"}','{"x":NaN}']:
            with self.subTest(raw=raw),self.assertRaises(ValueError):
                propose("test",self.ds,lambda body:{"done":True,"response":raw})

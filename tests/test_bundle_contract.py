import hashlib
import json
import tempfile
from pathlib import Path
import unittest
import zipfile
from fieldwork.workspace import Workspace
from fieldwork.replay import verify_bundle

class BundleContractTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        ws=Workspace(self.root/"db.sqlite3")
        ws.import_csv("demo",b"x\ny\n",False)
        self.bundle=self.root/"good.zip"
        self.bundle.write_bytes(ws.bundle("SELECT x FROM demo",True))

    def rewrite(self,member,transform):
        dest=self.root/"bad.zip"
        with zipfile.ZipFile(self.bundle) as source,zipfile.ZipFile(dest,"w") as out:
            files={name:source.read(name) for name in source.namelist()}
            manifest=json.loads(files.pop("manifest.json"))
            if member=="manifest.json":
                transform(manifest)
            else:
                files[member]=transform(files[member])
                manifest["sha256"][member]=hashlib.sha256(files[member]).hexdigest()
            for name,raw in files.items():out.writestr(name,raw)
            out.writestr("manifest.json",json.dumps(manifest))
        return dest

    def test_false_row_count(self):
        with self.assertRaisesRegex(ValueError,"row count"):
            verify_bundle(self.rewrite("manifest.json",lambda m:m.update(row_count=0)))

    def test_inconsistent_csv_even_with_valid_hash(self):
        with self.assertRaisesRegex(ValueError,"disagree"):
            verify_bundle(self.rewrite("result.csv",lambda raw:b"x\r\nz\r\n"))

    def test_duplicate_json_key(self):
        with self.assertRaisesRegex(ValueError,"Duplicate JSON"):
            verify_bundle(self.rewrite("result.json",lambda raw:b'{"columns":["x"],"rows":[],"rows":[["y"]]}'))

    def test_inconsistent_source_metadata(self):
        def change(m):m["datasets"][0]["rows"]=9
        with self.assertRaisesRegex(ValueError,"Source metadata mismatch"):
            verify_bundle(self.rewrite("manifest.json",change))

    def test_roundtrip(self):
        self.assertTrue(verify_bundle(self.bundle,True)["ok"])

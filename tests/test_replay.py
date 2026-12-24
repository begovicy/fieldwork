from pathlib import Path
import tempfile
import unittest
import zipfile
from fieldwork.workspace import Workspace
from fieldwork.replay import verify_bundle
from fieldwork.demo import load_demo

class ReplayTests(unittest.TestCase):
    def test_replay_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            ws=Workspace(root/"workspace.sqlite3")
            sql=load_demo(ws)
            bundle=root/"evidence.zip"
            bundle.write_bytes(ws.bundle(sql,True))
            self.assertTrue(verify_bundle(bundle,True)["result_matches"])
            bundle.write_bytes(ws.bundle(sql,False))
            self.assertTrue(verify_bundle(bundle)["ok"])
            with self.assertRaises(ValueError):verify_bundle(bundle,True)
    def test_tampered_bundle(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);ws=Workspace(root/"workspace.sqlite3")
            sql=load_demo(ws)
            before=root/"before.zip";before.write_bytes(ws.bundle(sql,True))
            after=root/"after.zip"
            with zipfile.ZipFile(before) as src,zipfile.ZipFile(after,"w") as dest:
                for n in src.namelist():dest.writestr(n,b"tampered" if n=="result.json" else src.read(n))
            with self.assertRaisesRegex(ValueError,"Digest mismatch"):verify_bundle(after)

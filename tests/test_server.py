from pathlib import Path
import tempfile
import threading
import unittest
from urllib.request import urlopen,Request
from urllib.error import HTTPError
import json
from fieldwork.server import Server
from fieldwork.workspace import Workspace

class ServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory()
        cls.server=Server(("127.0.0.1",0),Workspace(Path(cls.tmp.name)/"db.sqlite3"))
        cls.thread=threading.Thread(target=cls.server.serve_forever,daemon=True);cls.thread.start()
        cls.base=f"http://127.0.0.1:{cls.server.server_port}"
    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown();cls.server.server_close();cls.thread.join();cls.tmp.cleanup()
    def test_page_and_csp(self):
        with urlopen(self.base) as r:
            self.assertIn(b"SQL workspace",r.read())
            self.assertIn("frame-ancestors 'none'",r.headers["Content-Security-Policy"])
    def test_bad_host(self):
        with self.assertRaises(HTTPError) as e:urlopen(Request(self.base,headers={"Host":"evil.example"}))
        self.assertEqual(e.exception.code,403)
    def test_bad_origin(self):
        with self.assertRaises(HTTPError) as e:urlopen(Request(self.base+"/api/state",headers={"Origin":"https://evil.example"}))
        self.assertEqual(e.exception.code,403)
    def test_mutation_requires_token(self):
        with self.assertRaises(HTTPError) as e:urlopen(Request(self.base+"/api/demo",data=b"{}",method="POST"))
        self.assertEqual(e.exception.code,403)
    def test_import_query(self):
        headers={"X-Fieldwork-Key":self.server.key}
        with urlopen(Request(self.base+"/api/import?name=sample&infer=1",data=b"value\n12\n",headers=headers)) as r:self.assertEqual(json.load(r)["rows"],1)
        with urlopen(Request(self.base+"/api/query",data=b'{"sql":"SELECT sum(value) FROM sample"}',headers=headers)) as r:self.assertEqual(json.load(r)["rows"],[[12]])

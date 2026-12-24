"""Loopback-only interface; never expose to a network."""
import argparse
from http.server import HTTPServer,BaseHTTPRequestHandler
from pathlib import Path
import json
import secrets
from urllib.parse import urlsplit,parse_qs
import csv
import sqlite3
from .workspace import Workspace,MAX_BYTES,MAX_QUERY_ROWS,csv_bytes
from .demo import load_demo
from .assistant import propose

STATIC=Path(__file__).with_name("static")

class Server(HTTPServer):
    def __init__(self,address,workspace):
        self.workspace=workspace
        self.key=secrets.token_urlsafe(32)
        super().__init__(address,Handler)
    def get_request(self):
        conn,addr=super().get_request()
        conn.settimeout(12)
        return conn,addr

class Handler(BaseHTTPRequestHandler):
    server_version="Fieldwork"
    def send(self,body,kind,status=200,attachment=None,extra=None):
        self.send_response(status)
        self.send_header("Content-Type",kind)
        self.send_header("Content-Length",str(len(body)))
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Referrer-Policy","no-referrer")
        self.send_header("Content-Security-Policy","default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' data:; frame-ancestors 'none'; form-action 'none'; base-uri 'none'")
        if attachment:self.send_header("Content-Disposition",f'attachment; filename="{attachment}"')
        for key,value in (extra or {}).items():self.send_header(key,value)
        self.end_headers()
        try:self.wfile.write(body)
        except (BrokenPipeError,ConnectionResetError):pass

    def json(self,data,status=200):
        self.send(json.dumps(data,ensure_ascii=False,allow_nan=False).encode("utf-8"),"application/json; charset=utf-8",status)

    def permitted(self,write=False):
        port=self.server.server_port
        hosts={f"127.0.0.1:{port}",f"localhost:{port}"}
        if self.headers.get("Host") not in hosts:
            self.json({"error":"Invalid Host."},403);return False
        origin=self.headers.get("Origin")
        if origin and origin not in {"http://"+h for h in hosts}:
            self.json({"error":"Invalid Origin."},403);return False
        if write and not secrets.compare_digest(self.headers.get("X-Fieldwork-Key","").encode(),self.server.key.encode()):
            self.json({"error":"Invalid request token."},403);return False
        return True

    def body(self,limit):
        if self.headers.get("Transfer-Encoding"):raise ValueError("Transfer encoding not accepted.")
        length=int(self.headers.get("Content-Length","-1"))
        if not 0<=length<=limit:raise ValueError("Invalid request size.")
        raw=self.rfile.read(length)
        if len(raw)!=length:raise ValueError("Incomplete request.")
        return raw

    def do_GET(self):
        if not self.permitted():return
        try:
            path=urlsplit(self.path).path
            files={"/":("index.html","text/html"),"/app.js":("app.js","text/javascript"),"/explore.js":("explore.js","text/javascript"),"/style.css":("style.css","text/css")}
            if path in files:
                name,kind=files[path];self.send((STATIC/name).read_bytes(),kind+"; charset=utf-8")
            elif path=="/api/state":
                self.json({"key":self.server.key,"datasets":self.server.workspace.datasets(),"queries":self.server.workspace.queries()})
            else:self.json({"error":"Not found."},404)
        except (ValueError,OSError,sqlite3.Error) as exc:self.json({"error":str(exc)},400)

    def do_POST(self):
        if not self.permitted(True):return
        try:
            url=urlsplit(self.path);path=url.path;ws=self.server.workspace
            if path=="/api/import":
                q=parse_qs(url.query,strict_parsing=True,max_num_fields=2)
                if set(q)!={"name","infer"} or any(len(v)!=1 for v in q.values()) or q["infer"][0] not in ("0","1"):raise ValueError("Invalid import parameters.")
                self.json(ws.import_csv(q["name"][0],self.body(MAX_BYTES),q["infer"][0]=="1"));return
            data=json.loads(self.body(65536))
            if not isinstance(data,dict):raise ValueError("Expected JSON object.")
            if path=="/api/query":
                result=ws.query(data["sql"],data.get("limit",250));result.pop("sources");self.json(result)
            elif path=="/api/assistant":
                if set(data)!={"question"}:raise ValueError("Expected question only.")
                self.json(propose(data["question"],ws.datasets()))
            elif path=="/api/profile":self.json(ws.profile(data["name"]))
            elif path=="/api/save":
                ws.save_query(data["name"],data["sql"]);self.json({"ok":True})
            elif path=="/api/demo":self.json({"sql":load_demo(ws)})
            elif path=="/api/csv":
                result=ws.query(data["sql"],MAX_QUERY_ROWS)
                self.send(csv_bytes(result["columns"],result["rows"]),"text/csv; charset=utf-8",attachment="fieldwork-result.csv",
                          extra={"X-Result-Rows":str(len(result["rows"])),"X-Result-Truncated":"1" if result["truncated"] else "0"})
            elif path=="/api/export":
                include=data.get("sources",False)
                if type(include) is not bool:raise ValueError("Invalid sources flag.")
                self.send(ws.bundle(data["sql"],include),"application/zip",attachment="fieldwork-result.zip")
            else:self.json({"error":"Not found."},404)
        except (ValueError,TypeError,KeyError,OSError,csv.Error,sqlite3.Error,UnicodeError) as exc:self.json({"error":str(exc)},400)

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--workspace",type=Path,default=Path("fieldwork-data/workspace.sqlite3"))
    p.add_argument("--port",type=int,default=8780)
    args=p.parse_args(argv)
    if not 1024<=args.port<=65535:p.error("port must be 1024-65535")
    with Server(("127.0.0.1",args.port),Workspace(args.workspace)) as server:
        print(f"http://127.0.0.1:{server.server_port}",flush=True)
        try:server.serve_forever()
        except KeyboardInterrupt:pass

if __name__=="__main__":main()

"""Transactional CSV import, read-only SQL and portable evidence bundles."""
import base64
import csv
import hashlib
import io
import json
import math
from pathlib import Path
import re
import sqlite3
import time
import zipfile
from contextlib import closing

MAX_BYTES = 16 * 1024 * 1024
MAX_ROWS = 200_000
MAX_COLS = 96
MAX_TABLES = 24
MAX_RESULT = 4 * 1024 * 1024
MAX_QUERY_ROWS = 5000
NAME = re.compile(r"[a-zA-Z][a-zA-Z0-9_]{0,47}\Z")
INTEGER = re.compile(r"(?:0|-?[1-9][0-9]*)\Z")
REAL = re.compile(r"-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)(?:[eE][+-]?[0-9]+)?\Z")
FUNCTIONS = frozenset("abs avg count sum total min max round length lower upper trim ltrim rtrim substr replace coalesce ifnull nullif typeof hex instr printf date time datetime julianday strftime group_concat iif row_number rank dense_rank lag lead first_value last_value".split())

def digest(raw):
    return hashlib.sha256(raw).hexdigest()

def ident(value):
    return '"' + value.replace('"', '""') + '"'

def valid_name(name):
    if not isinstance(name,str) or not NAME.fullmatch(name) or name.lower().startswith(("sqlite_", "fw_")):
        raise ValueError("Table name: 1-48 ASCII letters, digits or underscores; start with a letter.")
    return name

def reader(raw):
    return csv.reader(io.TextIOWrapper(io.BytesIO(raw),encoding="utf-8-sig",newline=""),strict=True)

def kind(value):
    if not value:
        return None
    if len(value) <= 20 and INTEGER.fullmatch(value):
        return "INTEGER" if abs(int(value)) <= 2**53-1 else "TEXT"
    if len(value) <= 24 and REAL.fullmatch(value):
        mantissa=value.lower().split("e")[0]
        if len(mantissa.replace("-","").replace(".","").lstrip("0")) <= 15 and math.isfinite(float(value)):
            return "REAL"
    return "TEXT"

def merge(a,b):
    if a is None:return b
    if b is None or a==b:return a
    if {a,b}=={"INTEGER","REAL"}:return "REAL"
    return "TEXT"

def inspect_csv(raw,infer):
    if not isinstance(raw,bytes) or not raw or len(raw)>MAX_BYTES:
        raise ValueError("CSV must contain 1 byte to 16 MiB.")
    it=reader(raw); names=next(it,[])
    if not names or len(names)>MAX_COLS:raise ValueError("Expected 1-96 column headers.")
    if any(not n.strip() or len(n)>128 or any(ord(c)<32 or ord(c)==127 for c in n) for n in names):
        raise ValueError("Invalid column name.")
    if len({n.casefold() for n in names})!=len(names):raise ValueError("Column names must be unique.")
    if any(n.casefold() in {"rowid","_rowid_","oid"} for n in names):raise ValueError("Reserved row identifier.")
    types=[None]*len(names); count=0
    for row in it:
        count+=1
        if count>MAX_ROWS or len(row)!=len(names):raise ValueError(f"Invalid row width or row limit at record {count}.")
        if any(len(v)>32768 or "\x00" in v for v in row):raise ValueError(f"Invalid cell at record {count}.")
        if infer:types=[merge(a,kind(b)) for a,b in zip(types,row)]
    return names,[t or "TEXT" for t in types],count

def converted(raw,types):
    it=reader(raw);next(it)
    for row in it:
        yield tuple(None if not x else int(x) if t=="INTEGER" else float(x) if t=="REAL" else x for x,t in zip(row,types))

def safe_cell(value):
    if isinstance(value,str) and value.lstrip().startswith(("=","+","-","@")):return "'"+value
    return value

def csv_bytes(columns,rows):
    output=io.StringIO(newline="")
    writer=csv.writer(output,lineterminator="\r\n")
    writer.writerow([safe_cell(x) for x in columns])
    writer.writerows([safe_cell(json.dumps(x) if isinstance(x,dict) else x) for x in row] for row in rows)
    return output.getvalue().encode("utf-8")

class Workspace:
    def __init__(self,path):
        self.path=Path(path).resolve()
        self.path.parent.mkdir(parents=True,exist_ok=True)
        with closing(self.connect()) as db,db:
            db.execute("CREATE TABLE IF NOT EXISTS fw_datasets(name TEXT PRIMARY KEY COLLATE NOCASE, sha256 TEXT NOT NULL, row_count INTEGER NOT NULL, columns_json TEXT NOT NULL, infer INTEGER NOT NULL, raw BLOB NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS fw_queries(name TEXT PRIMARY KEY COLLATE NOCASE, sql TEXT NOT NULL)")

    def connect(self):
        db=sqlite3.connect(self.path,timeout=3)
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("PRAGMA temp_store=FILE")
        db.execute("PRAGMA busy_timeout=3000")
        return db

    def import_csv(self,name,raw,infer=False):
        name=valid_name(name)
        if type(infer) is not bool:raise ValueError("infer must be boolean")
        names,types,count=inspect_csv(raw,infer)
        columns=[{"name":n,"type":t} for n,t in zip(names,types)]
        with closing(self.connect()) as db,db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT count(*) FROM fw_datasets").fetchone()[0]>=MAX_TABLES:raise ValueError("Dataset limit reached.")
            if db.execute("SELECT 1 FROM fw_datasets WHERE name=?",(name,)).fetchone():raise ValueError("Table already exists.")
            db.execute(f"CREATE TABLE {ident(name)} ("+", ".join(f"{ident(n)} {t}" for n,t in zip(names,types))+")")
            db.executemany(f"INSERT INTO {ident(name)} VALUES ("+",".join("?" for _ in names)+")",converted(raw,types))
            db.execute("INSERT INTO fw_datasets VALUES(?,?,?,?,?,?)",(name,digest(raw),count,json.dumps(columns,ensure_ascii=False),int(infer),raw))
        return {"name":name,"rows":count,"columns":columns,"sha256":digest(raw),"infer":infer}

    def datasets(self,db=None):
        if db is None:
            with closing(self.connect()) as conn:return self.datasets(conn)
        return [{"name":n,"sha256":h,"rows":r,"columns":json.loads(c),"infer":bool(i)} for n,h,r,c,i in
                db.execute("SELECT name,sha256,row_count,columns_json,infer FROM fw_datasets ORDER BY name COLLATE NOCASE")]

    def save_query(self,name,sql):
        name=valid_name(name)
        if not isinstance(sql,str) or not 1<=len(sql)<=16000:raise ValueError("Invalid query.")
        with closing(self.connect()) as db,db:
            db.execute("INSERT INTO fw_queries VALUES (?,?) ON CONFLICT(name) DO UPDATE SET sql=excluded.sql",(name,sql))

    def queries(self):
        with closing(self.connect()) as db:return [{"name":n,"sql":s} for n,s in db.execute("SELECT name,sql FROM fw_queries ORDER BY name COLLATE NOCASE")]

    def profile(self,name):
        name=valid_name(name)
        datasets={d["name"]:d for d in self.datasets()}
        if name not in datasets:raise ValueError("Unknown dataset.")
        d=datasets[name];rows=[];deadline=time.monotonic()+8
        for c in d["columns"]:
            remaining=deadline-time.monotonic()
            if remaining<=0:raise ValueError("Profile deadline exceeded.")
            col=ident(c["name"])
            fields=f"count(*)-count({col}),count(DISTINCT {col}),min({col}),max({col})"
            if c["type"] in {"INTEGER","REAL"}:fields+=f",avg({col})"
            vals=self.query(f"SELECT {fields} FROM {ident(name)}",limit=1,seconds=min(2,remaining))["rows"][0]
            rows.append({**c,"missing":vals[0],"distinct":vals[1],"min":vals[2],"max":vals[3],"mean":vals[4] if len(vals)>4 else None})
        return {"name":name,"rows":d["rows"],"columns":rows}

    def query(self,sql,limit=250,seconds=2,include_sources=False):
        if not isinstance(sql,str) or not sql.strip() or len(sql)>16000:raise ValueError("Query must contain 1-16000 characters.")
        if type(limit) is not int or not 1<=limit<=MAX_QUERY_ROWS:raise ValueError("Invalid query row limit.")
        with closing(self.connect()) as db:
            db.execute("BEGIN")
            datasets=self.datasets(db)
            tables={d["name"].casefold() for d in datasets}
            used=set();restricted=True
            db.execute("PRAGMA query_only=ON")
            def authorize(code,a,b,dbname,source):
                if not restricted:return sqlite3.SQLITE_OK
                if code==sqlite3.SQLITE_SELECT:return sqlite3.SQLITE_OK
                if code==sqlite3.SQLITE_READ and a and a.casefold() in tables and (dbname=="main" or (dbname is None and b=="" and source is None)):
                    used.add(a.casefold());return sqlite3.SQLITE_OK
                if code==sqlite3.SQLITE_FUNCTION and b and b.lower() in FUNCTIONS:return sqlite3.SQLITE_OK
                return sqlite3.SQLITE_DENY
            db.set_authorizer(authorize)
            limits=[]
            for name,value in (("SQLITE_LIMIT_LENGTH",MAX_RESULT),("SQLITE_LIMIT_SQL_LENGTH",16000),("SQLITE_LIMIT_COLUMN",192),("SQLITE_LIMIT_EXPR_DEPTH",80),("SQLITE_LIMIT_COMPOUND_SELECT",16),("SQLITE_LIMIT_ATTACHED",0)):
                if hasattr(db,"setlimit") and hasattr(sqlite3,name):
                    code=getattr(sqlite3,name);limits.append((code,db.setlimit(code,value)))
            deadline=time.monotonic()+seconds
            db.set_progress_handler(lambda:int(time.monotonic()>=deadline),1000)
            try:
                cursor=db.execute(sql)
                if not cursor.description:raise ValueError("Query must return rows.")
                columns=[x[0] for x in cursor.description]
                rows=[];size=0;truncated=False
                for row in cursor:
                    if len(rows)>=limit:truncated=True;break
                    safe=[]
                    for v in row:
                        if isinstance(v,bytes):safe.append({"base64":base64.b64encode(v).decode("ascii")})
                        elif isinstance(v,float) and not math.isfinite(v):raise ValueError("Nonfinite query result.")
                        elif type(v) is int and abs(v)>2**53-1:safe.append({"integer":str(v)})
                        else:safe.append(v)
                    size+=len(json.dumps(safe,ensure_ascii=False).encode("utf-8"))
                    if size>MAX_RESULT:truncated=True;break
                    rows.append(safe)
                cursor.close()
            except (sqlite3.Error, sqlite3.Warning) as exc:raise ValueError(f"Query rejected or interrupted: {exc}") from exc
            finally:
                db.set_progress_handler(None,0)
                restricted=False
                for code,old in limits:db.setlimit(code,old)
            used_datasets=[d for d in datasets if d["name"].casefold() in used]
            sources={}
            if include_sources:
                total=0
                for d in used_datasets:
                    n=d["name"]
                    total+=db.execute("SELECT length(raw) FROM fw_datasets WHERE name=?",(n,)).fetchone()[0]
                    if total>32*1024*1024:raise ValueError("Combined source export exceeds 32 MiB.")
                    sources[n]=db.execute("SELECT raw FROM fw_datasets WHERE name=?",(n,)).fetchone()[0]
            return {"columns":columns,"rows":rows,"truncated":truncated,"limit":limit,"datasets":used_datasets,"sql":sql,"sources":sources}

    def bundle(self,sql,include_sources=False):
        result=self.query(sql,MAX_QUERY_ROWS,include_sources=include_sources)
        raw=json.dumps({"columns":result["columns"],"rows":result["rows"]},ensure_ascii=False,allow_nan=False,separators=(",",":")).encode("utf-8")
        files={"query.sql":sql.encode("utf-8"),"result.csv":csv_bytes(result["columns"],result["rows"]),"result.json":raw}
        for name,source in result["sources"].items():files["sources/"+name+".csv"]=source
        manifest={"schema":1,"application":"fieldwork","sqlite_version":sqlite3.sqlite_version,"datasets":result["datasets"],
                  "truncated":result["truncated"],"row_count":len(result["rows"]),"result_limit":result["limit"],
                  "spreadsheet_formula_escaping":True,"includes_sources":include_sources,
                  "sha256":{name:digest(content) for name,content in files.items()}}
        out=io.BytesIO()
        with zipfile.ZipFile(out,"w",zipfile.ZIP_DEFLATED) as archive:
            for n,b in files.items():archive.writestr(n,b)
            archive.writestr("manifest.json",json.dumps(manifest,indent=2,ensure_ascii=False,allow_nan=False)+"\n")
        return out.getvalue()

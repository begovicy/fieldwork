"""Verify and optionally reproduce a Fieldwork export without extracting its files."""
import argparse
import json
import math
import re
import base64
from pathlib import Path
import sys
import tempfile
import zipfile
from .workspace import Workspace,digest,valid_name,MAX_BYTES,MAX_RESULT,MAX_QUERY_ROWS,csv_bytes,inspect_csv

MAX_ARCHIVE=64*1024*1024
def read_member(archive,name,limit):
    info=archive.getinfo(name)
    if info.file_size>limit:raise ValueError("Oversized bundle member")
    with archive.open(info) as stream:
        data=stream.read(limit+1)
    if len(data)>limit:raise ValueError("Oversized bundle member")
    return data

def unique_pairs(pairs):
    out={}
    for k,v in pairs:
        if k in out:raise ValueError("Duplicate JSON key")
        out[k]=v
    return out

def decode(raw):
    def invalid(value):raise ValueError("Nonfinite JSON constant")
    return json.loads(raw,object_pairs_hook=unique_pairs,parse_constant=invalid)

def integer(value,low,high):
    return type(value) is int and low<=value<=high

def valid_digest(value):
    return isinstance(value,str) and re.fullmatch(r"[0-9a-f]{64}",value) is not None

def valid_cell(value):
    if value is None or isinstance(value,str):return True
    if type(value) is int:return abs(value)<=2**53-1
    if type(value) is float:return math.isfinite(value)
    if isinstance(value,dict) and len(value)==1:
        if "integer" in value:
            v=value["integer"]
            return isinstance(v,str) and len(v)<=20 and re.fullmatch(r"-?[1-9][0-9]*",v) is not None and 2**53<=abs(int(v)) and -2**63<=int(v)<2**63
        if "base64" in value and isinstance(value["base64"],str):
            try:return base64.b64encode(base64.b64decode(value["base64"],validate=True)).decode()==value["base64"]
            except (ValueError,TypeError):return False
    return False

def validate_result(original,manifest):
    if not isinstance(original,dict) or set(original)!={"columns","rows"}:raise ValueError("Invalid result schema")
    columns,rows=original["columns"],original["rows"]
    if not isinstance(columns,list) or not 1<=len(columns)<=192 or not all(isinstance(c,str) for c in columns):raise ValueError("Invalid result columns")
    if not isinstance(rows,list) or len(rows)!=manifest["row_count"]:raise ValueError("Result row count mismatch")
    for row in rows:
        if not isinstance(row,list) or len(row)!=len(columns) or not all(valid_cell(v) for v in row):raise ValueError("Invalid result row")

def verify_bundle(path,replay=False):
    path=Path(path)
    if path.stat().st_size>MAX_ARCHIVE:raise ValueError("Oversized bundle")
    with zipfile.ZipFile(path) as z:
        names=z.namelist()
        if len(names)!=len(set(names)) or len(names)>28:raise ValueError("Invalid bundle entries")
        manifest=decode(read_member(z,"manifest.json",262144))
        if not isinstance(manifest,dict) or type(manifest.get("schema")) is not int or manifest.get("schema")!=1 or manifest.get("application")!="fieldwork":raise ValueError("Unsupported manifest")
        if type(manifest.get("includes_sources")) is not bool or type(manifest.get("truncated")) is not bool:raise ValueError("Invalid manifest flags")
        if manifest.get("spreadsheet_formula_escaping") is not True or not integer(manifest.get("result_limit"),1,MAX_QUERY_ROWS) or not integer(manifest.get("row_count"),0,manifest["result_limit"]):raise ValueError("Invalid result metadata")
        if not isinstance(manifest.get("sha256"),dict) or not all(valid_digest(v) for v in manifest["sha256"].values()):raise ValueError("Invalid digests")
        datasets=manifest["datasets"]
        if not isinstance(datasets,list) or len(datasets)>24:raise ValueError("Invalid dataset metadata")
        expected={"query.sql","result.csv","result.json"}
        sources={}
        for d in datasets:
            if not isinstance(d,dict) or not valid_digest(d.get("sha256")) or type(d.get("infer")) is not bool or not integer(d.get("rows"),0,200000):raise ValueError("Invalid dataset metadata")
            cols=d.get("columns")
            if not isinstance(cols,list) or not 1<=len(cols)<=96 or any(not isinstance(c,dict) or set(c)!={"name","type"} or not isinstance(c["name"],str) or c["type"] not in ("INTEGER","REAL","TEXT") for c in cols):raise ValueError("Invalid dataset columns")
            name=valid_name(d["name"])
            if name.casefold() in {x.casefold() for x in sources}:raise ValueError("Duplicate datasets")
            sources[name]=d
            if manifest["includes_sources"]:expected.add("sources/"+name+".csv")
        if set(names)!=expected|{"manifest.json"} or set(manifest["sha256"])!=expected:raise ValueError("Bundle entries mismatch")
        if sum(z.getinfo(name).file_size for name in expected if name.startswith("sources/")) > 32*1024*1024:raise ValueError("Combined source size exceeds 32 MiB")
        verified={};payload={}
        for name in sorted(expected):
            limit=MAX_BYTES if name.startswith("sources/") else (64000 if name=="query.sql" else 12*MAX_RESULT)
            b=read_member(z,name,limit)
            if digest(b)!=manifest["sha256"][name]:raise ValueError("Digest mismatch: "+name)
            verified[name]=True;payload[name]=b
        for name,d in sources.items():
            if manifest["includes_sources"] and digest(payload["sources/"+name+".csv"])!=d["sha256"]:raise ValueError("Source digest mismatch")
        original=decode(payload["result.json"])
        validate_result(original,manifest)
        if csv_bytes(original["columns"],original["rows"])!=payload["result.csv"]:raise ValueError("CSV and JSON results disagree")
        if manifest["includes_sources"]:
            for name,d in sources.items():
                headers,types,count=inspect_csv(payload["sources/"+name+".csv"],d["infer"])
                if count!=d["rows"] or [{"name":n,"type":t} for n,t in zip(headers,types)]!=d["columns"]:raise ValueError("Source metadata mismatch")
        result={"ok":True,"verified_files":len(verified),"replayed":False}
        if replay:
            if datasets and not manifest["includes_sources"]:raise ValueError("Original sources are needed to replay")
            with tempfile.TemporaryDirectory() as tmp:
                ws=Workspace(Path(tmp)/"workspace.sqlite3")
                for name,d in sources.items():
                    got=ws.import_csv(name,payload["sources/"+name+".csv"],d["infer"])
                    if got["rows"]!=d["rows"] or got["columns"]!=d["columns"]:raise ValueError("Dataset schema mismatch")
                actual=ws.query(payload["query.sql"].decode("utf-8"),limit=manifest["result_limit"])
                match=original=={"columns":actual["columns"],"rows":actual["rows"]} and actual["truncated"]==manifest["truncated"]
                result.update(ok=match,replayed=True,result_matches=match)
        return result

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("bundle",type=Path)
    p.add_argument("--replay",action="store_true")
    args=p.parse_args(argv)
    try:
        report=verify_bundle(args.bundle,args.replay)
        print(json.dumps(report,indent=2))
        return 0 if report["ok"] else 1
    except (ValueError,KeyError,TypeError,OSError,zipfile.BadZipFile,RuntimeError,OverflowError) as exc:
        print(f"fieldwork: {exc}",file=sys.stderr)
        return 2

if __name__=="__main__":sys.exit(main())

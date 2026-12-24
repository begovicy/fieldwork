"""Verify and optionally reproduce a Fieldwork export without extracting its files."""
import argparse
import json
from pathlib import Path
import sys
import tempfile
import zipfile
from .workspace import Workspace,digest,valid_name,MAX_BYTES,MAX_RESULT,MAX_QUERY_ROWS

MAX_ARCHIVE=64*1024*1024
def read_member(archive,name,limit):
    info=archive.getinfo(name)
    if info.file_size>limit:raise ValueError("Oversized bundle member")
    with archive.open(info) as stream:
        data=stream.read(limit+1)
    if len(data)>limit:raise ValueError("Oversized bundle member")
    return data

def verify_bundle(path,replay=False):
    path=Path(path)
    if path.stat().st_size>MAX_ARCHIVE:raise ValueError("Oversized bundle")
    with zipfile.ZipFile(path) as z:
        names=z.namelist()
        if len(names)!=len(set(names)) or len(names)>28:raise ValueError("Invalid bundle entries")
        manifest=json.loads(read_member(z,"manifest.json",262144))
        if not isinstance(manifest,dict) or manifest.get("schema")!=1 or manifest.get("application")!="fieldwork":raise ValueError("Unsupported manifest")
        if type(manifest.get("includes_sources")) is not bool or type(manifest.get("truncated")) is not bool:raise ValueError("Invalid manifest flags")
        datasets=manifest["datasets"]
        if not isinstance(datasets,list) or len(datasets)>24:raise ValueError("Invalid dataset metadata")
        expected={"query.sql","result.csv","result.json"}
        sources={}
        for d in datasets:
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
        result={"ok":True,"verified_files":len(verified),"replayed":False}
        if replay:
            if datasets and not manifest["includes_sources"]:raise ValueError("Original sources are needed to replay")
            with tempfile.TemporaryDirectory() as tmp:
                ws=Workspace(Path(tmp)/"workspace.sqlite3")
                for name,d in sources.items():
                    got=ws.import_csv(name,payload["sources/"+name+".csv"],d["infer"])
                    if got["rows"]!=d["rows"] or got["columns"]!=d["columns"]:raise ValueError("Dataset schema mismatch")
                actual=ws.query(payload["query.sql"].decode("utf-8"),limit=MAX_QUERY_ROWS)
                original=json.loads(payload["result.json"])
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
    except (ValueError,KeyError,TypeError,OSError,zipfile.BadZipFile,RuntimeError) as exc:
        print(f"fieldwork: {exc}",file=sys.stderr)
        return 2

if __name__=="__main__":sys.exit(main())

"""Inspect only sealed paired results; on completion retain every branch and audit file."""
import argparse
import datetime
import gzip
import hashlib
import io
import json
from pathlib import Path
import subprocess
import tarfile

HERE=Path(__file__).resolve().parent
PLAN=json.loads((HERE/"protocol.json").read_text())
OUT=HERE.parents[2]/"results/arena-route"/PLAN["id"]
REMOTE=json.loads((OUT/"dispatch.json").read_text())["remote"]
APP=HERE.parent/"tools/remote.py"

def remote(args):
    return subprocess.check_output(["python3",APP,args])

def immutable(path,data):
    if path.exists():
        if path.read_bytes()!=data: raise ValueError(("Conflicting sealed artifact",path))
    else:
        path.parent.mkdir(parents=True,exist_ok=True)
        with path.open("xb") as out:out.write(data)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive",action="store_true")
    args=parser.parse_args()
    read='''python3 -B -c 'import json, pathlib
p=pathlib.Path(".")
state=json.loads((p/"progress.json").read_text())
ledger=(p/"closed.jsonl").read_text().splitlines() if (p/"closed.jsonl").exists() else []
print(json.dumps(dict(progress=state,pairs=list(map(json.loads,ledger)),origins=len(list(p.glob("pairs/*/origin.json"))),branches=len(list(p.glob("pairs/*/*.json.gz"))))))' '''
    check=json.loads(remote("cd "+REMOTE+" && "+read))
    rows=check["pairs"]; keys={(r["id"],r["seed"]) for r in rows}
    assert len(keys)==len(rows)
    score=lambda e:{"1-0":1.,"1/2-1/2":.5,"0-1":0.}[e["result"]]
    check["rawWhitePoints"]={a:sum(score(r["arms"][a]["ending"]) for r in rows) for a in PLAN["moves"]}
    now=datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    if rows or args.archive:
        immutable(OUT/("status-"+now+".json"),json.dumps(check,indent=2).encode())
    print(json.dumps({k:v for k,v in check.items() if k!="pairs"}))
    if not args.archive:return
    if check["progress"]["stage"]!="complete":raise ValueError("Only complete terminal archives can be fetched")
    assert len(rows)==96
    members=["closed.jsonl","decision.json","progress.json","manifest.json","panel.json","build.json","fixture/result.json","pairs"]
    data=remote("tar -C "+REMOTE+" -czf - "+" ".join(members))
    with tarfile.open(fileobj=io.BytesIO(data),mode="r:gz") as tar:
        for member in tar:
            if not member.isfile():continue
            path=Path(member.name)
            if path.is_absolute() or ".." in path.parts:raise ValueError(member.name)
            immutable(OUT/path,tar.extractfile(member).read())
    assert len(list((OUT/"pairs").glob("*/result.json")))==96
    assert len(list((OUT/"pairs").glob("*/*.json.gz")))==192
    for r in rows:
        d=OUT/"pairs"/f"board{r['id']:02}-s{r['seed']}"
        assert r==json.loads((d/"result.json").read_text())
        sigs=[]
        for a in PLAN["moves"]:
            v=json.loads(gzip.decompress((d/(a+".json.gz")).read_bytes()))
            sigs.append(v["signatures"])
            assert v["clocks"]==r["clocks"] and v["ending"]==r["arms"][a]["ending"]
        assert sigs[0]==sigs[1] and hashlib.sha256(json.dumps(sigs[0]).encode()).hexdigest()==r["signaturesSHA256"]
    print("Verified 96 native snapshot pairs, 192 terminal branch receipts.")

if __name__=="__main__":main()

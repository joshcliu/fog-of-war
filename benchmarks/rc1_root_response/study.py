"""Test whether purifying a private root policy makes its continuations exploitable."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from statistics import mean
from tempfile import TemporaryDirectory
import gzip
import json
import shutil
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.rc1_solver_frontier.study import policy
from benchmarks.paper_clock.study import save, sha

HERE=Path(__file__).parent


def inspect(case,parent,out):
    base=parent/(case["panel"]+"-"+str(case["family"]))
    record=json.loads((base/"report.json").read_text())
    reference=policy(base/"warm")
    with TemporaryDirectory() as tmp:
        file=Path(tmp)/"frontier"
        with gzip.open(base/"frontier.txt.gz","rb") as source, file.open("wb") as dest:
            shutil.copyfileobj(source,dest)
        assert sha(file)==record["snapshot"]
        start=time.monotonic()
        result=subprocess.run([out/"probe",file],capture_output=True,text=True,timeout=240,check=True)
        elapsed=time.monotonic()-start
    scores={}
    selected=None
    verified=[]
    for line in result.stdout.splitlines():
        fields=line.split()
        if fields[0]=="policy":
            t=int(fields[1])
            assert set(fields[2::3])==set(reference[t]["raw"])
            for i in range(2,len(fields),3):
                a=fields[i]
                assert abs(reference[t]["raw"][a]-float(fields[i+1]))<1e-10
                assert abs(reference[t]["play"][a]-float(fields[i+2]))<1e-10
            verified.append(t)
        elif fields[0]=="selected":
            selected=bool(int(fields[1]))
        else:
            scores[fields[0]]=list(map(float,fields[1:]))
    assert verified==[64,256] and selected is not None and len(scores)==12
    return dict(panel=case["panel"],family=case["family"],selected=selected,
                snapshots=record["snapshot"],scores=scores,seconds=elapsed,
                policies={k:reference[k] for k in verified})


def main(path):
    plan=json.loads(path.read_text())
    parent=ROOT/plan["parent"]
    out=ROOT/"results"/plan["id"]
    out.mkdir(exist_ok=False)
    save(out/"protocol.json",plan)
    build=json.loads((parent/"build.json").read_text())
    for name,digest in build["sources"].items():
        assert sha(parent/"sources"/name)==digest
    subprocess.run(["c++","-std=c++17","-pthread","-O3","-I",str(parent/"sources"),
                    HERE/"probe.cpp","-o",out/"probe"],check=True)
    subprocess.run([out/"probe"],check=True)
    cases=json.loads((parent/"selection.json").read_text())
    assert len(cases)==12
    with ThreadPoolExecutor(max_workers=2) as pool:
        rows=list(pool.map(lambda r:inspect(r,parent,out),cases))
    save(out/"decisions.json",rows)
    def gain(row,k,index):
        s=row["scores"]
        return s[f"256-{k}-earlyProposal"][index]-s[f"256-{k}-earlyNative"][index]
    panels={}
    for group in ("all","submitted","weighted"):
        subset=[r for r in rows if group=="all" or r["panel"]==group]
        panels[group]={name:dict(lateOpponent=mean(gain(r,k,0) for r in subset),
                                 lateBestResponse=mean(gain(r,k,1) for r in subset),
                                 rawMinusPublishedBestAt256=mean(r["scores"][f"256-{k}-raw"][1]-r["scores"][f"256-{k}-native"][1] for r in subset))
                       for k,name in enumerate(("gadget","prior"))}
    n=sum(r["selected"] for r in rows)
    gate=n>=3 and all(v["lateBestResponse"]>=.01 and v["lateOpponent"]>=-.02 for v in panels["all"].values()) and all(
        v["lateBestResponse"]>0 for g,cells in panels.items() if g!="all" for v in cells.values())
    report=dict(cases=len(rows),selected=n,panels=panels,advance=gate,
                files={str(f.relative_to(ROOT)):sha(f) for f in (parent/"build.json",parent/"selection.json",path,HERE/"probe.cpp",Path(__file__).resolve(),out/"probe",out/"decisions.json")})
    save(out/"summary.json",report)
    print(json.dumps(report),flush=True)

if __name__=="__main__":
    main(Path(sys.argv[1]).resolve())

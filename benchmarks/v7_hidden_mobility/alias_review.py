"""Measure single-board observation branching against real v7 and v6 filter telemetry."""
from collections import defaultdict
import gzip
import json
from math import log2
from pathlib import Path
from statistics import median
import subprocess
import tempfile

ROOT=Path(__file__).resolve().parents[2]
HERE=Path(__file__).resolve().parent
def gz(path):
    with gzip.open(path,"rt") as f:return json.load(f)
def traces(path):
    with gzip.open(path,"rt") as f:return [json.loads(l) for l in f]

def review():
    src=ROOT/"results/sketch5-v6-tactical-sampler-games-2026-11-21-v1/sources"
    cases=sorted((ROOT/"results/sketch5-v6-tactical-sampler-200-2026-11-21-v1/match").glob("*/replay.json.gz"))
    cases=[(p.parent,gz(p)["frames"]) for p in cases]
    inputs=[" ".join(f["move"]+" "+f["black" if f["ply"]%2 else "white"] for f in frames[1:]) for _,frames in cases]
    with tempfile.TemporaryDirectory() as tmp:
        exe=Path(tmp)/"aliases"
        subprocess.run(["c++","-std=c++17","-O3","-I",src,HERE/"audit_aliases.cpp","-o",exe],check=True)
        output=subprocess.run([exe],input="\n".join(inputs)+"\n",capture_output=True,text=True,check=True)
    lines=output.stdout.splitlines()
    assert len(cases)==len(lines)==200
    groups=defaultdict(list)
    for (folder,frames),line in zip(cases,lines):
        aliases=list(map(int,line.split()))
        assert len(aliases)==len(frames)-1
        for side in ("white","black"):
            log=traces(folder/(side+".jsonl.gz"))
            for k,(old,new) in enumerate(zip(log,log[1:]),1):
                # Our turn k+1 is immediately after an opponent move, except White's opening.
                ply=2*k+int(side=="black")
                if ply>=len(frames) or old.get("approximateBelief",True) or new.get("approximateBelief",True):continue
                if not (new.get("positions",0)>0 and old.get("positions",0)>0):continue
                before=old["positions"]
                bucket="small" if before<1000 else "medium" if before<100000 else "large"
                band="one" if aliases[ply-1]==1 else "2-7" if aliases[ply-1]<8 else "8+"
                groups[bucket,band].append((log2(new["positions"]/before),new["beliefSeconds"]))
    report={f"{b}-{a}":dict(turns=len(v),medianLog2Growth=median(x[0] for x in v),
                        medianUpdateMs=1000*median(x[1] for x in v)) for (b,a),v in sorted(groups.items())}
    dest=ROOT/"results/local-v7-hidden-branching-audit.json"
    dest.write_text(json.dumps(dict(games=len(cases),groups=report),indent=2)+"\n")
    print(report)
if __name__=="__main__":review()

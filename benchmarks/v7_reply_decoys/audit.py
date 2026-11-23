"""Grade frozen private reply models against the actual moves of frozen v7 and v6."""
from collections import defaultdict
import gzip
import json
from math import exp, log, log1p
from pathlib import Path
import random
from statistics import mean
import subprocess
import tempfile
from benchmarks.compute_slot import compute_slot
from benchmarks.v7_hidden_reply.build import MOBILITY,PREDICTOR,ROOT,HERE as THREAT

HERE=Path(__file__).resolve().parent
PLAN=json.loads((HERE/"offline-protocol.json").read_text())
DEV="sketch5-v6-tactical-sampler-200-2026-11-21-v1"

def load_rows(exe,study):
    cases=[]
    for path in sorted((ROOT/"results"/study/"match").glob("*/replay.json.gz")):
        game=json.load(gzip.open(path))
        spec=json.loads((path.parent/"spec.json").read_bytes())
        names={"tactical":"v7","submitted-v6":"v6","ordinary":"v7","v6":"v6","v7":"v7"}
        sides=[names.get(game[s]) for s in ("white","black")]
        if not any(sides):continue
        cases.append((spec,sides,game["frames"]))
    inp="".join(" ".join(f["move"] for f in frames[1:])+"\n" for _,_,frames in cases)
    output=subprocess.run([exe],input=inp,capture_output=True,text=True,check=True).stdout.split("end\n")
    assert output.pop()=="" and len(output)==len(cases)
    rows=[]
    for (spec,sides,frames),lines in zip(cases,output):
        for line in lines.splitlines():
            ply,aliases,raw,adjust,y=line.split();ply=int(ply)
            family=sides[ply%2]
            if family is None:continue
            assert (int(y)==0 or ply+1==len(frames)-1)
            rows.append(dict(study=study,game=spec["id"],seed=spec["seed"],ply=ply,family=family,
                             aliases=int(aliases),raw=float(raw),adjusted=float(adjust),y=int(y)))
    return rows

def calibrated(p,b):
    odds=p/(1-p)*exp(b)
    return odds/(1+odds)

def fit(rows,k):
    lo,hi=-12.,12.
    for _ in range(45):
        b=(lo+hi)/2
        if sum(calibrated(r[k],b)-r["y"] for r in rows)>0:hi=b
        else:lo=b
    return (lo+hi)/2

def summarize(rows,intercepts):
    def cost(r,k):
        p=calibrated(r[k],intercepts[k])
        return -log(p) if r["y"] else -log1p(-p)
    delta=[cost(r,"raw")-cost(r,"adjusted") for r in rows]
    blocks=defaultdict(list)
    for r,d in zip(rows,delta):blocks[r["study"],r["seed"]].append(d)
    entries=[(sum(d),len(d)) for d in blocks.values()]
    rng=random.Random(3200367891);draws=[]
    for _ in range(10000):
        selected=rng.choices(entries,k=len(entries))
        draws.append(sum(a for a,b in selected)/sum(b for a,b in selected))
    draws.sort()
    return dict(decisions=len(rows),losses=sum(r["y"] for r in rows),multi=sum(r["aliases"]>1 for r in rows),
                rawLoss=mean(cost(r,"raw") for r in rows),adjustedLoss=mean(cost(r,"adjusted") for r in rows),
                improvement=mean(delta),paired95=[draws[249],draws[9749]],openingBlocks=len(entries))

def run(out):
    out.mkdir(exist_ok=False)
    stages=[DEV,*PLAN["validation"]]
    with tempfile.TemporaryDirectory() as d:
        tmp=Path(d);src=MOBILITY/"sources"
        main=(src/"brain.cpp").read_text().split("int main(",1)[0]
        main+='\nnamespace obscuro {\n#include "private_reply.hpp"\n#include "reply.hpp"\n}\n'
        (tmp/"probe.cpp").write_text(main+(HERE/"probe.inc").read_text())
        exe=tmp/"probe"
        subprocess.run(["c++","-std=c++17","-O3","-pthread","-I",src,"-I",PREDICTOR.parent,
                        "-I",THREAT,"-I",HERE,tmp/"probe.cpp","-o",exe],check=True)
        panels=[load_rows(exe,s) for s in stages]
    cal={k:fit(panels[0],k) for k in ("raw","adjusted")}
    test=panels[1]+panels[2]
    groups={s:p for s,p in zip(stages[1:],panels[1:])}
    groups.update({f:[r for r in test if r["family"]==f] for f in ("v7","v6")})
    groups["all"]=test
    summary={k:summarize(v,cal) for k,v in groups.items()}
    total=summary["all"]
    result=dict(intercepts=cal,devDecisions=len(panels[0]),devLosses=sum(r["y"] for r in panels[0]),groups=summary,
        passes=(total["losses"]>=25 and total["decisions"]>=200 and total["paired95"][0]>0 and
                all(g["improvement"]>0 for g in summary.values())))
    with gzip.open(out/"observations.jsonl.gz","wt") as f:
        for panel in panels:
            for row in panel:print(json.dumps(row),file=f)
    (out/"result.json").write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps(result))
if __name__=="__main__":
    with compute_slot("v7-obscuro-decoy-audit"):
        run(ROOT/"results/local-v7-obscuro-decoy-audit-2026-11-23-v1")

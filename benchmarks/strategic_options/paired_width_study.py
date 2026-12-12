"""Measure the anytime two-level planner against its full 128-board reference."""
from collections import Counter
from hashlib import sha256
from math import isfinite
from pathlib import Path
from statistics import mean,median
from time import monotonic
import json
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.strategic_options.first_reply_study import FirstReply,LIB,WEIGHTS,compute_slot,read,save,sha,torch
from benchmarks.strategic_options.paired_width import decide,safe_menu

DESIGN=Path(__file__).resolve().with_name("paired_width_design.json")
SUPPLY=ROOT/"results/local-wide-first-reply-support-2026-11-17-v1/forecasts.json"


def select():
    choices=[]
    used=set()
    byside=Counter()
    cases=read(SUPPLY)["cases"]
    for c in sorted(cases,key=lambda x:sha256(f'paired-width/{x["folder"]}/{x["ply"]}'.encode()).digest()):
        if c["seed"] in used or byside[c["seat"]]>=12:continue
        folder=ROOT/c["folder"];side=c["seat"]
        with (folder/"candidate.jsonl").open() as stream:
            r=next(r for r in map(json.loads,stream) if r["ply"]==c["ply"])
        menu=safe_menu(r);guard=r.get("kingGuard") or {};values=guard.get("values") or {}
        alt=[a for a in menu if a!=r["move"] and isinstance(values.get(a),(int,float)) and isfinite(values[a])]
        if not alt or r["move"] not in menu:continue
        a=min(alt,key=lambda a:(-values[a],a))
        choices.append(dict(seed=c["seed"],side=side,folder=c["folder"],ply=c["ply"],actions=[r["move"],a],
                       order=c["order"],digest=r["digest"]))
        used.add(c["seed"]);byside[side]+=1
    if not choices:return []
    cap=min(byside["white"],byside["black"])
    return [c for side in ("white","black") for c in [r for r in choices if r["side"]==side][:cap]]


def run():
    torch.set_num_threads(1)
    model=FirstReply(LIB,WEIGHTS)
    out=ROOT/"results"/read(DESIGN)["id"];out.mkdir(exist_ok=False)
    fixtures=select()
    save(out/"origins.json",fixtures)
    save(out/"protocol.json",read(DESIGN))
    assert fixtures
    rows=[]
    interruptionReceipts={}
    for i,c in enumerate(fixtures):
        folder=ROOT/c["folder"]
        with (folder/"candidate.jsonl").open() as f:row=next(r for r in map(json.loads,f) if r["ply"]==c["ply"])
        assert row["digest"]==c["digest"]
        views=[fr[c["side"]] for fr in read(folder/"replay.json")["frames"][:c["ply"]+1]]
        ordered=[row["roots"][ix] for ix in c["order"]]
        results={}
        for arm in (("exact","hybrid","timed") if i%2==0 else ("timed","hybrid","exact")):
            result=decide(model,row,views,c["actions"],ordered,monotonic()+(.75 if arm=="timed" else 90),
                          deep=128 if arm=="exact" else 32)
            if arm=="exact" and i<2:
                ref=model.decide(row,views,c["actions"],monotonic()+90,compare=True)
                assert max(abs(a-b) for a,b in zip(result["stages"][-1]["values"],ref["values"]["oracle"],strict=True))<1e-8
            assert arm=="timed" or result["reason"]=="complete"
            results[arm]=result
        if i==0:
            for stop in (32,64,96):
                def interrupted(stage):
                    if stage["roots"]==stop:raise TimeoutError
                r=decide(model,row,views,c["actions"],ordered,monotonic()+90,publish=interrupted)
                ref=next(s for s in results["hybrid"]["stages"] if s["roots"]==stop)
                assert r["reason"]=="deadline" and r["stages"][-1]["values"]==ref["values"] and r["choice"]==ref["choice"]
                interruptionReceipts[str(stop)]=r["choice"]
            assert decide(model,row,views,c["actions"],ordered,monotonic()-1)["stages"]==[]
        rows.append(dict(origin=i,**results))
    def gap(r):return r["values"][1]-r["values"][0]
    stats={}
    for name in ("deep32","hybrid","timed"):
        match=[];err=[];times=[];n128=0
        for row in rows:
            truth=row["exact"]["stages"][-1]
            result=row["hybrid" if name=="deep32" else name]
            stages=result["stages"]
            s=stages[0 if name=="deep32" else -1] if stages else None
            match.append(int((s["choice"] if s else 0)==truth["choice"]))
            if s:err.append(abs(gap(s)-gap(truth)))
            n128+=int(bool(s and s["roots"]==128))
            times.append((s["seconds"] if s else result["seconds"]) if name=="deep32" else result["seconds"])
        stats[name]=dict(agrees=sum(match),outOf=len(rows),available=len(err),meanAbsoluteGapError=mean(err) if err else None,
                         completed128=n128,medianSeconds=median(times))
    exact_time=median(r["exact"]["seconds"] for r in rows)
    h=stats["hybrid"];a=stats["deep32"];t=stats["timed"]
    passed=h["meanAbsoluteGapError"]<a["meanAbsoluteGapError"] and h["agrees"]>=a["agrees"] and t["completed128"]>=.8*len(rows) and t["medianSeconds"]<=.75*exact_time
    save(out/"review.json",dict(n=len(rows),summary=stats,full128MedianSeconds=exact_time,passedEngineeringGate=passed,
         interruptionReceipts=interruptionReceipts,independentAllGroupParity=2,rows=rows,sourceForecastsHash=sha(SUPPLY),
         code={str(p.relative_to(ROOT)):sha(p) for p in (DESIGN,Path(__file__).resolve(),DESIGN.with_name("paired_width.py"),LIB,WEIGHTS)}))
    print(stats,"ref",exact_time,"gate",passed,flush=True)


if __name__=="__main__":
    with compute_slot("test deep-first paired width under interruption"):
        run()


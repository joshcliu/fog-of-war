"""Does knowing which losses are visible improve prediction of actual defensive replies?"""
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from math import exp, log
from pathlib import Path
import random
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from referee import FowBoard, fow_moves, outcome, position_key
from benchmarks.public_policy.private_stream import Stream
from benchmarks.scouting_value.study import read,save,checksum
from benchmarks.scouting_value.visible_losses import certified
from benchmarks.compute_slot import compute_slot

PLAN=ROOT/"benchmarks/plans/local-visible-losing-replies-2026-11-15-v1.json"


def inspect(job):
    folder,side,entries=job
    frames=read(ROOT/folder/"replay.json")["frames"]
    actor="black" if side=="white" else "white"
    index=int(actor=="black")
    stream=Stream(actor)
    b=FowBoard()
    history=Counter({position_key(b):1})
    results=[]
    wanted={r["ply"]:r for r in entries}
    for t,(f,g) in enumerate(zip(frames,frames[1:])):
        features=stream.observe(f[actor],f["clocks"][index])
        if t in wanted:
            original=wanted[t]
            assert features is not None
            ruled=certified(features["view"],index==0,features["ep"],features["legal"])
            # Open the factual board at this point to label each allowed action.
            truth=set()
            for m in fow_moves(b):
                b.push(m); k=position_key(b); history[k]+=1
                end=outcome(b,history)
                if end and end[0]==("1-0" if index else "0-1"):truth.add(m.uci())
                history[k]-=1;b.pop()
            n=len(features["legal"])
            safe=n-len(truth)
            assert abs(original["fraction"]-safe/n)<1e-12
            assert original["escaped"]==(g["move"] not in truth)
            results.append(dict(original,menu=n,safe=safe,certified=len(ruled),false=sorted(ruled-truth),
                                actual=g["move"],recognizedLoss=g["move"] in ruled, view=features["view"]))
        if features is not None:stream.record(g["move"])
        b.push_uci(g["move"]);history[position_key(b)]+=1
    assert len(results)==len(entries)
    return results


def inputs(r,extended):
    def log_odds(allowed):return log((r["safe"]+.5)/(allowed-r["safe"]+.5))
    original=log_odds(r["menu"])
    basic=[1.,float(r["recapture"]),original]
    return basic+[log_odds(r["menu"]-r["certified"])-original] if extended else basic


def predict(weights,x):
    z=sum(a*b for a,b in zip(weights,x,strict=True))
    return 1/(1+exp(-max(-35.,min(35.,z))))


def fit(rows,extended):
    x=[inputs(r,extended) for r in rows]
    y=[float(r["escaped"]) for r in rows]
    weights=[0.]*len(x[0])
    for _ in range(400):
        step=0.
        for j in range(len(weights)):
            prob=[predict(weights,v) for v in x]
            penalty=1. if j else 0.
            gradient=sum((t-p)*v[j] for t,p,v in zip(y,prob,x))-penalty*weights[j]
            curvature=sum(p*(1-p)*v[j]**2 for p,v in zip(prob,x))+penalty
            delta=max(-1.,min(1.,gradient/max(curvature,1e-9)))
            weights[j]+=delta
            step=max(abs(delta),step)
        if step<1e-8:break
    return weights


def summarize(rows,models):
    families=defaultdict(list)
    sums=[0.,0.]
    for r in rows:
        scores=[(predict(w,inputs(r,bool(i)))-r["escaped"])**2 for i,w in enumerate(models)]
        for i,v in enumerate(scores):sums[i]+=v
        families[r["seed"]].append(scores[0]-scores[1])
    clusters=[(sum(v),len(v)) for v in families.values()]
    rng=random.Random(1267001)
    draws=[]
    for _ in range(5000):
        sample=rng.choices(clusters,k=len(clusters))
        draws.append(sum(t for t,n in sample)/sum(n for t,n in sample))
    draws.sort()
    return dict(turns=len(rows),families=len(clusters),certified=sum(r["certified"] for r in rows),
                false=sum(len(r["false"]) for r in rows), knownBlunders=sum(r["recognizedLoss"] for r in rows),
                totalBlunders=sum(not r["escaped"] for r in rows),turnsWithCertificate=sum(r["certified"]>0 for r in rows),
                brier=[s/len(rows) for s in sums],gain=(sums[0]-sums[1])/len(rows),interval=[draws[124],draws[4874]])


def main():
    plan=read(PLAN)
    for p,h in plan["pins"].items():assert checksum(ROOT/p)==h,p
    out=ROOT/plan["output"];out.mkdir(exist_ok=False);save(out/"protocol.json",plan)
    targets=defaultdict(list)
    for r in read(ROOT/plan["positions"]):targets[r["game"]].append(r)
    games=read(ROOT/plan["origins"])["games"]
    jobs=[(g["folder"],g["side"],targets[g["id"]]) for g in games if g["id"] in targets]
    with ProcessPoolExecutor(4) as pool:
        rows=[r for group in pool.map(inspect,jobs,chunksize=2) for r in group]
    assert len(rows)==sum(map(len,targets.values()))
    save(out/"positions.json",rows)
    assert all(not r["false"] for r in rows)
    base=read(ROOT/plan["cohorts"])
    train=[r for r in rows if r["cohort"] in base["discovery"]]
    test=[r for r in rows if r["cohort"] in base["validation"]]
    assert {r["seed"] for r in train}.isdisjoint(r["seed"] for r in test)
    models=[fit(train,extended) for extended in (False,True)]
    reports={k:summarize(v,models) for k,v in (("train",train),("heldout",test))}
    gate=reports["heldout"]["gain"]>=.004 and reports["heldout"]["interval"][0]>0 and reports["heldout"]["turnsWithCertificate"]>=40
    save(out/"result.json",dict(models=models,reports=reports,passed=gate))
    print(reports,gate)


if __name__=="__main__":
    with compute_slot("test defenders' ability to recognize losing replies from their private positions"):
        main()

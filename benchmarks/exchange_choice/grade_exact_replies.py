"""Score the independent exact-reply replication and its actual clock-bounded choices."""
from collections import Counter,defaultdict
from pathlib import Path
import json
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import numpy as np
from benchmarks.compute_slot import compute_slot
from benchmarks.exchange_choice.exact_reply_study import ID
from benchmarks.exchange_choice.grade_tactical_menus import reached
from benchmarks.submission_composition.study import read,save,sha


def grade():
    path=ROOT/f"benchmarks/plans/{ID}.json"
    plan=read(path)
    dest=ROOT/plan["output"]
    receipt=read(dest/"receipt.json")
    assert sha(path)==receipt["protocol"]==sha(dest/"protocol.json") and receipt["sealed"]==sha(dest/"forecasts.json")
    assert all(sha(ROOT/k)==v for k,v in {**plan["hashes"],**plan["remoteHashes"]}.items())
    rows=read(dest/"forecasts.json")
    assert len(rows)==3*len(plan["test"])
    selected=defaultdict(list)
    for r in rows:
        if r["status"]=="sealed":selected[r["game"]].append(r)
    families=defaultdict(list)
    opp=defaultdict(list)
    late=[]
    decisions=[]
    aligned=set()
    all_changes=0
    timely_changes=0
    cases=[]
    for s in plan["test"]:
        if not selected[s["game"]]:continue
        labels=reached(s,selected[s["game"]])
        for row in selected[s["game"]]:
            y=labels[row["ply"]]
            scores=[]
            for a in ("base","fitted"):
                d=row["forecasts"][a]
                assert abs(sum(d.values())-1)<1e-7
                scores.append(1+sum(p*p for p in d.values())-2*d.get(y,0))
            gain=scores[0]-scores[1]
            cases.append(dict(game=s["game"],ply=row["ply"],seed=s["seed"],opponent=s["opponent"],scores=scores,label=y))
            families[s["seed"]].append(gain);opp[s["opponent"]].append(gain)
            sh=row["shadow"]
            if sh is None:continue
            assert s["frozenActor"]
            b,f=sh["base"],sh["fitted"];ba,fa=sh["baseAll"],sh["fittedAll"]
            assert f["roots"]==b["roots"]==ba["done"]==fa["done"]
            for arm in ("base","fitted","baseAll","fittedAll"):
                controller=sh[arm]
                ok=controller["done"]>=min(8,controller["roots"])
                assert ok==(controller["firstPublished"] is not None)
                assert controller["selected"]==int(ok and controller["values"][1]-controller["values"][0]>.03)
            if max(b["seconds"],f["seconds"])>.45:late.append([s["game"],row["ply"]])
            t=f["selected"]-b["selected"]
            complete=fa["selected"]-ba["selected"]
            timely_changes+=bool(t);all_changes+=bool(complete)
            if t and t==complete:aligned.add(s["seed"])
            decisions.append(dict(id=s["game"],seed=s["seed"],ply=row["ply"],**sh))
    sizes=np.array([len(g) for g in families.values()])
    sums=np.array([sum(g) for g in families.values()])
    ix=np.random.default_rng(plan["seed"]).integers(len(sizes),size=(20000,len(sizes)))
    ci=np.quantile(sums[ix].sum(1)/sizes[ix].sum(1),[.025,.975]).tolist()
    cells={k:dict(n=len(v),gain=np.mean(v)) for k,v in opp.items()}
    timings={}
    for key in ("base","fitted"):
        data=[d[key] for d in decisions]
        timings[key]=dict(eligible=len(data),published=sum(r["firstPublished"] is not None for r in data),
                          full=sum(r["done"]==r["roots"] for r in data),medianRoots=np.median([r["done"] for r in data]),
                          switches=sum(r["selected"] for r in data),medianSeconds=np.median([r["seconds"] for r in data]),
                          worstSeconds=max(r["seconds"] for r in data))
    timing=timings["fitted"]
    fg=(len(families)>=24 and ci[0]>0 and all(c["gain"]>=0 for c in cells.values() if c["n"]>=12))
    sg=(len(aligned)>=4 and timing["published"]>=.9*timing["eligible"] and not late)
    result=dict(receipt=receipt,statuses=dict(Counter(r["status"] for r in rows)),families=len(families),scored=len(cases),
                scores=np.mean([r["scores"] for r in cases],axis=0).tolist(),gain=float(sums.sum()/sizes.sum()),paired95=ci,
                cells=cells,timing=timings,overruns=late,timedChanges=timely_changes,allChanges=all_changes,
                alignedFamilies=sorted(aligned),forecastPassed=bool(fg),decisionPassed=bool(sg),earnedPlayingTrial=bool(fg and sg),
                cases=cases,decisions=decisions,code=sha(Path(__file__)))
    out=ROOT/"results"/(ID.replace("sketch5-","local-")+"-review.json")
    if out.exists():assert read(out)==result
    else:save(out,result)
    print(json.dumps({k:v for k,v in result.items() if k not in ("cases","decisions","receipt","code","overruns")}))
    print("Overruns:",len(late))


if __name__=="__main__":
    with compute_slot("grade matched-clock exact-reply replication"):grade()

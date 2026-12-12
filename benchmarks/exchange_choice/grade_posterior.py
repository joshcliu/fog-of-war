"""Independent postgame score of hidden-square and king forecasts after conditioning."""
from collections import Counter,defaultdict
from pathlib import Path
import json
import sys
import numpy as np

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.exchange_choice.private_posterior import ID,ROLES,ARMS
from benchmarks.submission_composition.study import read,save,sha


def interval(cases,key,j,seed):
    by=defaultdict(list)
    for row in cases:
        v=row[key]
        if v is not None:by[row["seed"]].append(v[j]-v[3])
    if not by:return None
    sizes=np.array([len(v) for v in by.values()])
    sums=np.array([sum(v) for v in by.values()])
    idx=np.random.default_rng(seed).integers(len(sizes),size=(20000,len(sizes)))
    return dict(gain=float(sums.sum()/sizes.sum()),families=len(by),n=int(sizes.sum()),
                interval=np.quantile(sums[idx].sum(1)/sizes[idx].sum(1),[.025,.975]).tolist())


def grade():
    path=ROOT/f"benchmarks/plans/{ID}.json";plan=read(path)
    out=ROOT/plan["output"];receipt=read(out/"receipt.json")
    assert receipt["posteriors"]==sha(out/"posteriors.json") and receipt["protocol"]==sha(path)==sha(out/"protocol.json")
    assert all(sha(ROOT/k)==v for k,v in {**plan["hashes"],**plan["remoteHashes"]}.items())
    rows=read(out/"posteriors.json")
    assert len(rows)==len(plan["test"])*3
    cases=[]
    by=defaultdict(list)
    for r in rows:
        if r["status"]=="sealed":by[r["game"]].append(r)
    for spec in plan["test"]:
        frames=read(ROOT/spec["replay"])["frames"]
        for r in by[spec["game"]]:
            i=r["ply"]
            assert frames[i+1]["move"]==r["action"]
            f=frames[i+2]
            index=[sq for sq,v in enumerate(f[spec["side"]]) if v=="?"]
            assert index==r["hiddenSquares"] and index
            raw="".join(f["board"][sq] for sq in index)
            assert all(v=="-" or v.isupper()!=(spec["side"]=="white") for v in raw)
            truth=raw.lower()
            pred=np.zeros((4,len(index),len(ROLES)))
            for hidden,weights in r["byHidden"].items():
                assert len(hidden)==len(index) and hidden.count("k")==truth.count("k")
                for s,ch in enumerate(hidden):
                    pred[:,s,ROLES.index(ch)]+=weights
            assert np.allclose(pred.sum(axis=2),1.)
            target=np.eye(len(ROLES))[[ROLES.index(c) for c in truth]]
            sq_brier=np.square(pred-target).sum(axis=2).mean(axis=1)
            king=None
            if "k" in truth:
                probs=pred[:,:,ROLES.index("k")]
                assert np.allclose(probs.sum(axis=1),1.)
                king=np.square(probs-target[:,ROLES.index("k")]).sum(axis=1).tolist()
            cases.append(dict(seed=spec["seed"],game=spec["game"],ply=i,opponent=spec["opponent"],
                              squares=sq_brier.tolist(),king=king,placements=len(r["byHidden"]),truthPresent=truth in r["byHidden"],
                              compatible=r["states"],ess=r["ess"]))
    primary=[r for r in cases if r["placements"]>=2]
    summary={a:interval(primary,"squares",j,plan["seed"]) for j,a in enumerate(ARMS[:3])}
    king={a:interval(primary,"king",j,plan["seed"]) for j,a in enumerate(ARMS[:3])}
    threshold=all(summary[a] and summary[a]["families"]>=24 and summary[a]["interval"][0]>0 for a in ("unique","base"))
    passed=bool(threshold and king["base"] and king["base"]["gain"]>=0)
    result=dict(receipt=receipt,statuses=dict(Counter(r["status"] for r in rows)),games=len(plan["test"]),supported=len(cases),
                informative=len(primary),trueHiddenPlacementOnSupport=sum(r["truthPresent"] for r in cases),
                truePlacementInformative=sum(r["truthPresent"] for r in primary),
                meanSquareBrier=dict(zip(ARMS,np.mean([r["squares"] for r in primary],axis=0).tolist())) if primary else {},
                primary=summary,king=king,allSupported=interval(cases,"squares",2,plan["seed"]),passed=passed,cases=cases,code=sha(Path(__file__)))
    destination=ROOT/"results"/(ID.replace("sketch5-","local-")+"-review.json")
    if destination.exists():assert read(destination)==result
    else:save(destination,result)
    print(json.dumps({k:v for k,v in result.items() if k not in ("cases","code","receipt")}))


if __name__=="__main__":
    with compute_slot("verify and score one-step hidden-board posteriors"):grade()

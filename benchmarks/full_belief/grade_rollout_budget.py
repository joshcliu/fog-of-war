"""Grade sealed paired-rollout forecasts against player-restored terminal continuations."""
from collections import Counter,defaultdict
from itertools import combinations
from pathlib import Path
import json
import sys
import numpy as np

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.full_belief.repeatability import load as twin_returns
from benchmarks.submission_composition.study import read,save,sha

HERE=Path(__file__).parent
ARMS=("native","firstShort","short","terminal")


def middle_returns(plan):
    root=ROOT/plan["output"]
    previous=read(root/"independent-replay.json")
    assert previous["verifiedGames"]==512 and sha(root/"review.json")==previous["resultHash"]
    assert read(root/"protocol.json")==plan and sha(root/"protocol.json")==previous["protocol"]
    returns=np.full((32,2,4,2),np.nan)
    close=np.full_like(returns,np.nan)
    captures=np.full_like(returns,np.nan)
    receipts={}
    for j in plan["jobs"]:
        c=plan["cases"][str(j["parent"])]
        f=root/f"branch-{j['index']:04d}"/"result.json"
        r=read(f)
        assert r["job"]==j and r["status"]=="complete" and min(r["clocks"])>0
        cell=(c["index"],plan["opponents"].index(j["opponent"]),j["repeat"],j["action"])
        assert receipts.setdefault(cell[:3],(j["seed"],r["receipt"]))==(j["seed"],r["receipt"])
        assert np.isnan(returns[cell])
        returns[cell]={"1-0":float(c["side"]=="white"),"0-1":float(c["side"]=="black"),"1/2-1/2":.5}[r["result"]]
        close[cell]=r["plies"]<=6
        captures[cell]=r["plies"]<=6 and r["reason"]=="King capturable"
    assert np.isfinite(returns).all()
    for i in range(32):
        for op in (0,1):
            assert len({receipts[i,op,k][0] for k in range(4)})==4
    return returns,close,captures


def twin_endings(design):
    source=read(ROOT/design["priorAudit"])
    closed=np.full((32,2,2,2,2),np.nan)
    captures=np.full_like(closed,np.nan)
    for file,segment in zip(design["plans"],source["segments"]):
        p=read(ROOT/file)
        root=ROOT/p["output"]
        assert sha(root/"progress.jsonl")==segment["progress"]
        for line in (root/"progress.jsonl").read_text().splitlines():
            row=json.loads(line)
            if not row["ok"]:continue
            j=p["jobs"][row["index"]]
            c=p["cases"][str(j["parent"])]
            r=read(root/f"branch-{j['index']:04d}"/"result.json")
            assert r["job"]==j
            cell=(c["family"],p["opponents"].index(j["opponent"]),j["repeat"],c["variant"],j["action"])
            closed[cell]=r["plies"]<=6
            captures[cell]=r["plies"]<=6 and r["reason"]=="King capturable"
    return closed,captures


def estimate(values,seed):
    x=np.asarray(values)
    assert x.ndim==1 and len(x)>0 and np.isfinite(x).all()
    draws=np.random.default_rng(seed).integers(len(x),size=(20000,len(x)))
    return dict(mean=float(x.mean()),ci95=np.quantile(x[draws].mean(1),[.025,.975]).tolist())


def cross_repeat(matrix,seed):
    family=defaultdict(list)
    for m in matrix:
        cells=defaultdict(list)
        for op in range(2):
            for held in range(4):
                y=m[op,held]
                available=[i for i in range(4) if i!=held]
                for n in (1,2,3):
                    pts=[]
                    for subset in combinations(available,n):
                        values=m[op,list(subset)].mean(0)
                        pts.append(y[int(values[1]>values[0])]-y[0])
                    cells[n].append(np.mean(pts))
        for k in cells:family[k].append(np.mean(cells[k]))
    return {**{str(k):estimate(v,seed) for k,v in family.items()},
            "threeMinusOne":estimate(np.subtract(family[3],family[1]),seed)}


def panel(rows,matrix,at_six,capture,seed,on_missing=None):
    accepted=[]
    for idx,choices in sorted(rows.items()):
        assert len(choices)==3 and len({r["repeat"] for r in choices})==3
        m=matrix[idx]
        actual_close=at_six[idx]
        if np.isnan(m).any():
            if on_missing is None:continue
            m=np.nan_to_num(m,nan=on_missing)
        # Shapes are defender, all repeats/hidden situations, action.
        per_action=m.reshape(2,-1,2).mean(1)
        scores={}
        chosen={arm:[] for arm in ARMS}
        for r in choices:
            short=r["trials"]["short"]
            chosen["native"].append(0)
            chosen["firstShort"].append(short["first"])
            chosen["short"].append(short["move"])
            chosen["terminal"].append(r["trials"]["terminal"]["move"])
        for arm,arms in chosen.items():
            scores[arm]=per_action[:,arms].mean(1).tolist()
        fracs=[s["leaves"].get("terminal",0)/(2*s["pairs"]) for r in choices
               if (s:=r["trials"]["short"])["pairs"]]
        accepted.append(dict(index=idx,scores=scores,choice=chosen,seed=choices[0]["seed"],
                             observedSix=float(np.nanmean(actual_close)),
                             captureSix=float(np.nanmean(capture[idx])),simulatedSix=float(np.mean(fracs)) if fracs else None))
    diffs={}
    base=np.asarray([r["scores"]["short"] for r in accepted])
    for arm in ("native","terminal","firstShort"):
        diff=base-np.asarray([r["scores"][arm] for r in accepted])
        diffs[arm]=dict(**estimate(diff.mean(1),seed),defenderMeans=diff.mean(0).tolist())
    alltrials=[r for group in rows.values() for r in group]
    timings={}
    for t in ("short","terminal"):
        r=[v["trials"][t] for v in alltrials]
        timings[t]=dict(count=len(r),withPair=sum(x["pairs"]>0 for x in r),
                        pairsMedian=float(np.median([x["pairs"] for x in r])),pliesMedian=float(np.median([x["plies"] for x in r])),
                        rootSlotsMedian=float(np.median([x["distinctRootSlots"] for x in r])),
                        over400ms=sum(x["elapsed"]>.400 for x in r),maxSeconds=max(x["elapsed"] for x in r),
                        switched=sum(x["move"]==1 for x in r),
                        unanimousOrigins=sum(len(set(x["trials"][t]["move"] for x in g))==1 for g in rows.values()))
    hazard=np.asarray([(r["simulatedSix"],r["observedSix"],r["captureSix"]) for r in accepted if r["simulatedSix"] is not None])
    return dict(families=len(accepted),scoreRates={a:np.mean([r["scores"][a] for r in accepted],axis=0).tolist() for a in ARMS},
                comparisons=diffs,timings=timings,simulatedObservedCaptureAtSix=hazard.mean(0).tolist(),
                hazardExcess=estimate(hazard[:,0]-hazard[:,1],seed),cases=accepted)


def main():
    path=Path(sys.argv[1])
    registration=read(path)
    design=registration["method"]
    out=ROOT/registration["output"]
    p=read(out/"protocol.json")
    assert p==registration
    sealed=read(out/"seal.json")
    assert sha(out/"choices.json")==sealed["choices"] and sha(ROOT/p["method"]["model"])==sealed["model"]
    assert sha(ROOT/"benchmarks/plans"/(design["id"]+".json"))==sealed["plan"] and p["method"]==design
    assert all(sha(ROOT/k)==v for k,v in p["hashes"].items())
    origins={(r["panel"],r["index"]):r for r in read(ROOT/p["origins"])}
    preds=defaultdict(lambda:defaultdict(list))
    for r in read(out/"choices.json"):
        key=r["panel"],r["idx"]
        origin=origins[key]
        assert r["actions"]==origin["actions"] and r["seed"]==origin["originSeed"]
        for trial in r["trials"].values():
            assert trial["pairs"]*2==sum(trial["leaves"].values())
            assert trial["distinctRootSlots"]<=len(origin["roots"]) and trial["move"] in (0,1)
        preds[key[0]][key[1]].append(r)
    td=read(HERE/"repeatability_design.json")
    cells=twin_returns(td)
    tm,tc=twin_endings(td)
    assert np.array_equal(np.isnan(cells),np.isnan(tm))
    middle,mm,mc=middle_returns(read(ROOT/design["middle"]))
    seed=design["seed"]
    primary=panel(preds["twin"],cells,tm,tc,seed)
    secondary=panel(preds["middle"],middle,mm,mc,seed)
    bounds={str(a):panel(preds["twin"],cells,tm,tc,seed,a)["comparisons"] for a in (0,.5,1)}
    passed=all(primary["comparisons"][arm]["ci95"][0]>0 and min(primary["comparisons"][arm]["defenderMeans"])>=0
               and secondary["comparisons"][arm]["mean"]>0 and min(secondary["comparisons"][arm]["defenderMeans"])>=0
               for arm in ("terminal","native"))
    enough=all(pan["timings"]["short"]["withPair"]>=.9*pan["timings"]["short"]["count"] for pan in (primary,secondary))
    def hazard_trigger(pan):
        pred,observed,_=pan["simulatedObservedCaptureAtSix"]
        return pred>2*observed and pred-observed>=.08
    independent=cross_repeat(middle,seed)
    result=dict(passed=bool(passed and enough),twin=primary,middle=secondary,missingSensitivity=bounds,
                repeatDiagnostic=independent,hazardTriggered=bool(all(hazard_trigger(pan) for pan in (primary,secondary))),
                code=sha(Path(__file__)),hazardDesign=sha(HERE/"rollout_hazard_design.json"),seal=sha(out/"seal.json"))
    save(ROOT/"results"/(p["id"].replace("sketch5-","local-",1)+".json"),result)
    for name,pan in (("twin",primary),("middle",secondary)):
        print(name,pan["families"],pan["scoreRates"],pan["comparisons"],pan["simulatedObservedCaptureAtSix"])
    print("repeat",independent,"passed",result["passed"],"hazard trigger",result["hazardTriggered"])

if __name__=="__main__":
    with compute_slot("audit sealed rollout decisions in paired terminal branches"):main()

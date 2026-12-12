"""Independently compare survival forecasts and actual paired returns on fresh origins."""
from collections import defaultdict
from pathlib import Path
import sys
import numpy as np

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.full_belief.grade_rollout_budget import estimate
from benchmarks.submission_composition.study import read,save,sha


def point(result,side):
    return {"1-0":float(side=="white"),"0-1":float(side=="black"),"1/2-1/2":.5}[result]


def main():
    path=Path(sys.argv[1]);plan=read(path);out=ROOT/plan["output"]
    assert read(out/"protocol.json")==plan and all(sha(ROOT/k)==h for k,h in plan["hashes"].items())
    seal=read(out/"seal.json")
    assert sha(path)==seal["plan"]
    by_id=defaultdict(dict)
    for name,digest in seal["arms"].items():
        assert sha(out/(name+".json"))==digest
        for r in read(out/(name+".json")):
            assert r["oracle"]==(name=="oracle") and r["pairs"]==plan["method"]["pairs"]
            key=name+"_"+r["policy"]
            assert key not in by_id[r["id"]]
            by_id[r["id"]][key]=r
    origins=read(ROOT/plan["inputs"]/"ordinary.json")
    assert set(by_id)=={r["id"] for r in origins} and len(origins)==seal["cases"]
    assert len({r["seed"] for r in origins})==len(origins)
    origin_table={r["id"]:r for r in origins}
    qualities=defaultdict(lambda:defaultdict(lambda:[[],[]]))
    provenance={}
    for panel,tag in (("exchange","exchange-choice-2026-11-18"),("fullmenu","full-menu-release-2026-11-17")):
        p=read(ROOT/"benchmarks/plans"/("sketch5-"+tag+"-v1.json"));root=ROOT/p["output"]
        previous=(ROOT/"results/local-exchange-choice-failure-review-2026-11-18-v1/review.json" if panel=="exchange"
                  else root/"challenger-review.json")
        meta=read(previous)
        if panel=="exchange":assert meta["games"]==256 and not meta["eligibleForGames"]
        else:assert len(meta["branches"])==80
        provenance[str(previous.relative_to(ROOT))]=sha(previous)
        pair_receipts={}
        for j in p["jobs"]:
            name=panel+"-"+str(j["parent"])
            if name not in by_id:continue
            c=p["cases"][str(j["parent"])]
            case=origin_table[name]
            assert c["actions"]==case["actions"] and c["originSeed"]==case["seed"]
            result_path=root/f"branch-{j['index']:04d}"/"result.json";res=read(result_path)
            assert res["status"]=="complete" and res["job"]==j and min(res["clocks"])>0
            group=(name,j["opponent"],j["repeat"])
            assert pair_receipts.setdefault(group,(j["seed"],res["receipt"]))==(j["seed"],res["receipt"])
            qualities[name][j["opponent"]][j["action"]].append([point(res["result"],c["side"]),float(res["plies"]<=6)])
            provenance[str(result_path.relative_to(ROOT))]=sha(result_path)
    records=[]
    for c in origins:
        name=c["id"]
        q=qualities[name]
        assert len(q)==2 and all(len(v)==2 for arms in q.values() for v in arms)
        true_rates=np.array(list(q.values())).mean(axis=(0,2))[:,1]
        arms=by_id[name]
        assert len(arms)==4
        r=dict(id=name,group=c["group"],opening=c["opening"],actual6=true_rates.tolist(),metrics={})
        for k,a in arms.items():
            hz=np.asarray(a["terminal"])/a["pairs"]
            brier=np.mean(true_rates*(1-hz)**2+(1-true_rates)*hz**2)
            move=a["move"]
            vs={op:float(np.mean(np.array(two[move])[:,0]-np.array(two[0])[:,0])) for op,two in q.items()}
            r["metrics"][k]=dict(hazard=float(hz.mean()),brier=float(brier),move=move,timely=a["timedPairs"],
                                 values=a["values"],advantage=vs)
        records.append(r)
    seed=plan["method"]["workerSeed"]
    def summary(rows):
        m={k:{} for k in records[0]["metrics"]}
        for k,line in m.items():
            group=[r["metrics"][k] for r in rows]
            for field in ("hazard","brier","move"):
                line[field]=float(np.mean([v[field] for v in group]))
            line["withTimelyPair"]=sum(v["timely"]>0 for v in group)
            line["medianTimelyPairs"]=float(np.median([v["timely"] for v in group]))
        def paired(values):
            clusters=defaultdict(list)
            for r,v in zip(rows,values):clusters[r["opening"]].append(v)
            return estimate([np.mean(group) for group in clusters.values()],seed)
        def diff(mode,field):
            values=[r["metrics"][mode+"_ordinary"][field]-r["metrics"][mode+"_shield"][field] for r in rows]
            return paired(values)
        gains={}
        for reference in ("native","ordinary"):
            total=[]
            opponents=defaultdict(list)
            for r in rows:
                g=r["metrics"]["private_shield"]["advantage"]
                base=r["metrics"]["private_ordinary"]["advantage"]
                a=[v-(base[k] if reference=="ordinary" else 0.) for k,v in g.items()]
                total.append(np.mean(a))
                for k,v in zip(g,a):opponents[k].append(v)
            gains[reference]=dict(paired(total),defenders={k:float(np.mean(v)) for k,v in opponents.items()})
        return dict(n=len(rows),openingFamilies=len({r["opening"] for r in rows}),actual=float(np.mean([np.mean(r["actual6"]) for r in rows])),arms=m,gains=gains,
                    privateForecastImprovement=diff("private","brier"),oracleForecastImprovement=diff("oracle","brier"))
    panels={k:summary([r for r in records if r["group"]==k]) for k in ("exchange","fullmenu")}
    combined=summary(records)
    forecast=(combined["privateForecastImprovement"]["ci95"][0]>0
              and all(p["privateForecastImprovement"]["mean"]>0
                      and abs(p["arms"]["oracle_shield"]["hazard"]-p["actual"])<abs(p["arms"]["oracle_ordinary"]["hazard"]-p["actual"])
                      for p in panels.values()))
    gates=forecast and all(combined["gains"][k]["ci95"][0]>0 and all(min(p["gains"][k]["defenders"].values())>=0
                          and p["arms"]["private_shield"]["withTimelyPair"]>=.9*p["n"] for p in panels.values())
                          for k in ("ordinary","native"))
    result=dict(passed=bool(gates),calibrationPassed=bool(forecast),combined=combined,panels=panels,records=records,
                auditCode=sha(Path(__file__)),seal=sha(out/"seal.json"),provenance=provenance)
    save(ROOT/"results/local-rollout-survival-actor-2026-11-18-v1.json",result)
    for k,p in panels.items():
        print(k,p["n"],p["actual"],{a:round(v["hazard"],4) for a,v in p["arms"].items()},p["gains"])
    print("pooled calibration",combined["privateForecastImprovement"],"forecast gate",forecast,"decision gate",gates)
if __name__=="__main__":
    with compute_slot("paired end-to-end grading of private survival actors"):main()

"""Audit all continuations and give each original two-move lottery equal weight."""
from collections import defaultdict
from pathlib import Path
import random
from statistics import mean
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.second_opinion.review_branches import review
from benchmarks.submission_composition.study import read,save


def summarize(folder):
    plan=read(folder/"protocol.json")
    assert plan==read(ROOT/"benchmarks/plans"/(plan["id"]+".json"))
    rows=read(folder/"rows.json")
    audit=read(folder/"independent-review.json")
    assert audit["branches"]==len(rows)==len(plan["jobs"])
    table={(r["job"]["parent"],r["job"]["repeat"],r["job"]["opponent"],r["job"]["action"]):r for r in rows}
    assert len(table)==len(rows)
    complete=all(r["status"]=="complete" for r in rows)
    results={}
    for opponent in ("release","misty-resolve"):
        origins=defaultdict(list)
        for c in plan["cases"].values():
            estimates=[]
            for rep in range(2):
                a,b=[table[c["index"],rep,opponent,j] for j in (0,1)]
                assert a["receipt"]==b["receipt"] and a["job"]["seed"]==b["job"]["seed"]
                def bounds(r):
                    if r["result"]=="*":
                        return [0,1]
                    pts=.5 if r["result"]=="1/2-1/2" else float((r["result"]=="1-0")==(c["side"]=="white"))
                    return [pts,pts]
                x,y=bounds(a),bounds(b)
                estimates.append(dict(native=x,alternative=y,delta=y[0]-x[1]))
            origins[c["cohort"],c["originGame"]].append((c,estimates))
        entries=[]
        strata=defaultdict(list)
        for (cohort,game),parts in origins.items():
            first=parts[0][0]
            native=first["actions"][0]
            mix=first["mixture"]
            assert len(set(mix))==2 and {c["actions"][1] for c,_ in parts}==set(mix)-{native}
            assert all(c["mixture"]==mix and c["actions"][0]==native for c,_ in parts)
            base=mean(v["native"][0] for _,vs in parts for v in vs)
            gain=.5*sum(mean(v["delta"] for v in vs) for _,vs in parts)
            entries.append(dict(cohort=cohort,game=game,native=native,mixture=mix,nativeMean=base,
                                conservativeGain=gain,components={c["actions"][1]:vs for c,vs in parts}))
            strata[cohort].append(gain)
        rng=random.Random(120612778)
        draws=sorted(mean(x for group in strata.values() for x in rng.choices(group,k=len(group))) for _ in range(5000))
        deltas=[r["conservativeGain"] for r in entries]
        interval=[draws[124],draws[4874]]
        baseline=sum(r["nativeMean"] for r in entries)
        results[opponent]=dict(origins=len(entries),nativePoints=baseline,mixedPoints=baseline+sum(deltas) if complete else None,
                               meanGain=mean(deltas),paired95=interval,byCohort={k:mean(v) for k,v in strata.items()},
                               passed=complete and interval[0]>0 and all(mean(v)>=0 for v in strata.values()),evidence=entries)
    output=dict(completed=sum(r["status"]=="complete" for r in rows),branches=len(rows),verifiedPlies=audit["verifiedLegalPlies"],
                passed=all(v["passed"] for v in results.values()),opponents=results)
    save(folder/"mixture-review.json",output)
    print({k:(v["nativePoints"],v["mixedPoints"],v["paired95"]) for k,v in results.items()},output["passed"])


if __name__=="__main__":
    with compute_slot("verify clocks and estimate the specified mixed policy on all 16 private triggers"):
        folder=Path(sys.argv[1])
        if not (folder/"independent-review.json").exists():review(folder)
        summarize(folder)

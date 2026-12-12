"""Measure the covariance gained by matching rollout seeds on previously closed positions."""
from collections import defaultdict
from pathlib import Path
import sys
import numpy as np

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha


def study(name):
    plan=read(ROOT/"benchmarks/plans"/(name+".json"))
    path=ROOT/plan["output"]/"rows.json"
    rows=read(path)
    assert len(rows)==len(plan["jobs"])
    table={}
    for r in rows:
        j=r["job"]
        assert r["status"]=="complete" and j==plan["jobs"][j["index"]]
        key=j["parent"],j["opponent"],j["repeat"],j["action"]
        assert key not in table
        table[key]=r
    results={}
    for opponent in ("release","misty-resolve"):
        groups=defaultdict(list)
        for c in plan["cases"].values():
            repeats=sorted(k[2] for k in table if k[:2]==(c["index"],opponent) and k[3]==0)
            arms=[[],[]]
            for rep in repeats:
                original,other=[table[c["index"],opponent,rep,a] for a in (0,1)]
                assert original["receipt"]==other["receipt"] and original["job"]["seed"]==other["job"]["seed"]
                for scores,row in zip(arms,(original,other)):
                    y=row["result"]
                    assert y in ("1-0","0-1","1/2-1/2")
                    scores.append(.5 if y=="1/2-1/2" else float((y=="1-0")==(c["side"]=="white")))
            a,b=np.array(arms)
            # Independent-arm sampling has variance Var(A)+Var(B).
            # Centering within a position removes variation in its underlying difficulty.
            family=(c.get("originOpponent",c.get("opponent")),c.get("originSeed",c.get("seed")))
            groups[family].append([np.var(b-a,ddof=1),np.var(a,ddof=1)+np.var(b,ddof=1)])
        family_sums=np.array([np.sum(vals,axis=0) for vals in groups.values()])
        matched,independent=family_sums.sum(axis=0)
        rng=np.random.default_rng(2201199000)
        bootstrap=family_sums[rng.integers(len(groups),size=(5000,len(groups)))].sum(axis=1)
        valid=bootstrap[:,1]>0
        ratio=bootstrap[valid,0]/bootstrap[valid,1]
        results[opponent]=dict(parents=sum(map(len,groups.values())),families=len(groups),
            withinParentVarianceRatio=float(matched/independent),familyBootstrap95=np.quantile(ratio,[.025,.975]).tolist(),
            nonzeroBootstrapDenominators=int(valid.sum()))
    return dict(results=results,rowsSha=sha(path),branches=len(rows))


if __name__=="__main__":
    with compute_slot("measure seed pairing on archived closed rollout returns"):
        studies={k:study(k) for k in ("sketch5-private-correction-returns-2026-11-14-v1",
                                      "sketch5-survival-continuations-2026-11-14-v1")}
        output=dict(studies=studies,metric="Within-parent sample variance of the matched difference, divided by summed within-arm variances; below one favors common seeds. Clocks and actual state fixed in both designs. Family bootstrap diagnostic, no cutoff.")
        save(ROOT/"results/closed-branch-seed-variance-2026-11-14.json",output)
        print(studies)

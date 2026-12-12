"""Play each follow-up in both observed situations and score observation-dependent choices."""
import argparse
from collections import Counter
from pathlib import Path
import sys
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import numpy as np
from benchmarks.branch_iteration.audit_planner_returns import wire_check
from benchmarks.plan_returns import native_ensemble_returns
from benchmarks.submission_composition.study import read


def contrast(scores, route):
    """Axes are repeat, observation and action. Estimate a blind choice on the opposite repeat."""
    if scores.shape!=(2,2,2) or sorted(route)!=[0,1]:
        raise ValueError("incomplete crossed design")
    observed=blind=0.
    for repeat in (0,1):
        observed+=sum(scores[repeat,v,route[v]] for v in (0,1))
        train=scores[1-repeat].mean(axis=0)
        ties=np.flatnonzero(train==train.max())
        blind+=float(scores[repeat].sum(axis=0)[ties].mean())
    return dict(observed=float(observed),blind=blind,uniform=float(scores.sum()/2.),
                byAction=scores.sum(axis=(0,1)).tolist(),
                interaction=float(np.mean(scores[:,0,0]-scores[:,0,1]-scores[:,1,0]+scores[:,1,1])))


def audit(plan,root):
    # A 2x2 decision that flips with observation must score four points against two.
    synthetic=np.array([[[1.,0.],[0.,1.]]]*2)
    assert contrast(synthetic,[0,1])["observed"]==4. and contrast(synthetic,[0,1])["blind"]==2.
    assert contrast(synthetic,[1,0])["observed"]==0.
    samples={}
    receipts={}
    plies=Counter()
    cases=plan["cases"]
    for j in plan["jobs"]:
        folder=root/f"branch-{j['index']:04d}"
        result=read(folder/"result.json")
        assert result["job"]==j and result["status"]=="complete"
        plies.update(wire_check(plan,root,j))
        c=cases[str(j["parent"])]
        pair=(j["parent"],j["repeat"],j["opponent"])
        assert receipts.setdefault(pair,result["receipt"])==result["receipt"]
        score={"1-0":float(c["side"]=="white"),"0-1":float(c["side"]=="black"),"1/2-1/2":.5}[result["result"]]
        key=(c["family"],j["opponent"],j["repeat"],c["variant"],j["action"])
        assert key not in samples
        samples[key]=score
    by_family={}
    families=sorted({c["family"] for c in cases.values()})
    assert len(samples)==len(families)*16
    totals={}
    for op in plan["opponents"]:
        rows=[]
        for f in families:
            rows_for_family=sorted((c for c in cases.values() if c["family"]==f),key=lambda c:c["variant"])
            assert len(rows_for_family)==2 and rows_for_family[0]["actions"]==rows_for_family[1]["actions"]
            route=[c["actions"].index(c["native"]) for c in rows_for_family]
            xs=np.array([[[samples[f,op,r,v,a] for a in (0,1)] for v in (0,1)] for r in (0,1)])
            metrics=contrast(xs,route)
            rows.append(metrics)
            by_family.setdefault(f,{})[op]=dict(**metrics,points=xs.tolist(),route=route)
        totals[op]={k:sum(r[k] for r in rows) for k in ("observed","blind","uniform")}
        totals[op]["outOf"]=4*len(families)
    gains=np.array([np.mean([(s["observed"]-s["blind"])/4. for s in by_family[f].values()]) for f in families])
    rng=np.random.default_rng(plan["seedBase"]+37)
    ci=np.quantile(gains[rng.integers(len(gains),size=(20000,len(gains)))].mean(axis=1),[.025,.975])
    return dict(games=len(samples),familyCount=len(families),points=totals,
        improvement=float(gains.mean()),paired95=ci.tolist(),familyOutcomes=by_family,
        auditedPlies=sum(plies.values()),sources=dict(plies),cleanExits=2*len(samples),
        supportsContingentTraining=bool(ci[0]>0 and all(s["observed"]>s["blind"] for s in totals.values())))


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--plan",required=True,type=Path)
    args=parser.parse_args()
    with patch.object(native_ensemble_returns,"audit",audit):
        native_ensemble_returns.run(read(args.plan),args.plan.resolve())

"""Independently recalculate paired effects and check private inference under swapped identities."""
from collections import defaultdict
from itertools import permutations
from pathlib import Path
import sys
import numpy as np

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha
from benchmarks.scouting_value.private_style_filter import encode, score
from research.private_opponent_style import ReplyMixture


def check_forecasts(folder):
    roster=read(folder/"roster.json");review=read(folder/"review.json")
    evidence={}
    for panel in ("public","linux"):
        model=ReplyMixture.load(read(folder/(panel+"-model.json")))
        assert sha(folder/(panel+"-model.json"))==review["scores"][panel]["sha"]
        scores={(r["id"],r["seat"]):r for r in read(folder/(panel+"-scores.json"))}
        specs=sorted((s for s in roster if s["test"] and s["panel"]==panel),key=lambda s:s["id"])[::7]
        count=cuts=0
        for s in specs:
            for g in encode(s):
                r=score(g,model);expected=scores[r["id"],r["seat"]]
                assert r==expected
                swapped=score(dict(g,defender=model.heads[(model.heads.index(g["defender"])+1)%len(model.heads)]),model)
                assert np.array_equal(np.array(r["sums"])[[0,1,2,4,5,6]],np.array(swapped["sums"])[[0,1,2,4,5,6]])
                # Direct log likelihood normalization at an intermediate position, with the
                # future suffix entirely withheld. Check the update independently of update().
                pos=len(g["events"])//2
                if pos:
                    likelihood=np.zeros(len(model.heads))
                    weights=model.start()
                    for state,y in g["events"][:pos]:
                        likelihood+=.5*np.log(model.forecasts(state)[1][:,y])
                        weights=model.update(state,y,weights)
                    q=np.exp(likelihood-likelihood.max());q/=q.sum()
                    assert np.allclose(q,weights,rtol=1e-12,atol=1e-14)
                    cuts+=1
                count+=1
        evidence[panel]=dict(seats=count,privatePrefixes=cuts)
    return evidence


def cross_score(folder):
    origins=read(folder/"origins.json");summary=read(folder/"review.json")
    assert sha(folder/"origins.json")==summary["rowsSha"]
    n=0
    for row in origins:
        for pair in row["pairs"]:
            g=np.array(pair["gap"]);R=len(g)
            s=g.mean(axis=1);h=(g[:,0]-g[:,1])/2
            def independent_product(x):
                return (x.sum()**2-x@x)/(R*(R-1))
            scores=[0.,0.,0.]
            for i,j in permutations(range(R),2):
                for op in (0,1):
                    for k,obs in enumerate([g[i,op],g[i,1-op],s[i]]):
                        p=.5 if obs==0 else float(obs>0)
                        scores[k]+=(p-.5)*g[j,op]/(2*R*(R-1))
            same,other,both=scores;y,z=independent_product(s),independent_product(h)
            assert np.allclose(pair["measured"],[y,z,y-z,same-other,same-both,both,same,other])
            n+=1
    return n


def check_rollouts(folder):
    result=read(folder/"review.json")
    rows=read(folder/"short-returns.json")
    assert sha(folder/"short-returns.json")==result["labels"] and sha(folder/"slope.json")==result["model"]
    assert {r["opening"] for r in rows["fit"]}.isdisjoint(r["opening"] for r in rows["test"])
    scored=read(folder/"ranks.json")
    grouped=defaultdict(list)
    for r in scored:
        if r["versusExplicitNative"] is not None:
            grouped[r["opening"]].append(r["versusExplicitNative"])
    a=np.array([np.mean(v,axis=0) for v in grouped.values()])
    assert np.allclose(a.mean(axis=0),result["meanVsNative"])
    rng=np.random.default_rng(951681038)
    ci=np.quantile(a[rng.integers(len(a),size=(10000,len(a)))].mean(axis=1),[.025,.975],axis=0).T
    # An unbiased correction recovers the average terminal move gap when averaging over the
    # choice of the complete repeat, holding a particular set of three prefix repeats fixed.
    verified=0; cost_sums=np.zeros(2)
    beta=np.array(read(folder/"slope.json")["beta"])
    for r in rows["test"]:
        jobs={(x["op"],x["repeat"],x["move"]):x for x in r["rows"]}
        assert all(0<=j["short"]<=j["cost"]+1e-6 for j in jobs.values())
        for move in r["actions"]:
            for op in ("release","misty-resolve"):
                vals=[jobs[op,i,move] for i in range(4)]
                for omit in range(4):
                    sub=[x for i,x in enumerate(vals) if i!=omit]
                    avg=np.mean([x["x"] for x in sub],axis=0)
                    estimates=[x["points"]+beta@(avg-x["x"]) for x in sub]
                    assert np.isclose(np.mean(estimates),np.mean([x["points"] for x in sub]))
                    verified+=1
        cost_sums+=next(np.array(t["means"][-2:]) for t in scored if t["cohort"]==r["cohort"] and t["id"]==r["id"])
    assert np.isclose(cost_sums[0]/cost_sums[1],result["clockRatio"])
    return dict(conditionalMeanChecks=verified,explicitReferenceOpenings=len(a),reference95=ci.tolist())


if __name__=="__main__":
    with compute_slot("independent style-filter and action-return audit"):
        base=ROOT/"results"
        a=base/"local-private-opponent-style-filter-2026-11-18-v1/referee-audited-attempt"
        b=base/"local-paired-defender-action-signal-2026-11-18-v1/registered-archives"
        c=base/"local-paired-rollout-control-variate-2026-11-18-v1"
        out=dict(forecasts=check_forecasts(a),recomputedPairs=cross_score(b),rollouts=check_rollouts(c),
                 code=sha(Path(__file__)),reports={str(p.relative_to(ROOT)):sha(p/"review.json") for p in (a,b,c)})
        save(b/"independent-audit.json",out)
        print(out)

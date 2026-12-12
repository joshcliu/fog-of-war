"""Train only the identity of a tactical deviation at a fixed exploration frequency."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import gzip
import json
import os
import shlex
import shutil
import subprocess
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.v6_live_forks.controller import replace
from benchmarks.v6_search_allocation.boundary_probe import replay, digest
from benchmarks.v6_sparring import build_actor, terminal_study as parent

SCALE = np.array([.15, .15, .15, .05, .4])


def distribution(rows, weights, native):
    if len(rows) != 3 or native not in rows:
        raise ValueError("Incomplete three-action menu")
    left, right = sorted(set(rows) - {native})
    delta = np.asarray(rows[left]) - np.asarray(rows[right])
    if delta.shape != (7,) or not np.isfinite(delta).all() or not (abs(delta[2:6]) > .025).any():
        raise ValueError("Invalid or indistinguishable alternatives")
    contrast = np.zeros(7)
    contrast[2:] = np.clip(delta[2:] / SCALE, -3., 3.)
    p_left = 1./(1.+np.exp(-4.*delta[1]-contrast@weights))
    return left, right, float(p_left), contrast


def policy(rows, weights, chosen, native):
    left, _, p_left, contrast = distribution(rows, weights, native)
    if chosen == native:
        return .75, np.zeros(7)
    return .25*(p_left if chosen==left else 1.-p_left), ((chosen==left)-p_left)*contrast


def build(plan, out):
    build_actor.build(ROOT/plan["base"], out)
    header = out/"sources/actor.hpp"
    s = header.read_text()
    start = s.index("        Vec logits;")
    marker = "        return info.actions[menu[selected]];"
    s = s[:start] + Path(__file__).with_name("fixed_rate.inc").read_text().rstrip() + s[s.index(marker, start)+len(marker):]
    header.write_text(replace(s,"fogitos-response-actor-v1","fogitos-fixed-departure-v1"))
    subprocess.run(["c++","-O3","-std=c++17","-pthread",out/"sources/brain.cpp","-o",out/"actor"],check=True)


def freeze(out, label, weights):
    # Different artifact header prevents accidental use of a prior actor's policy.
    if weights.shape != (7,) or not np.isfinite(weights).all():
        raise ValueError("Invalid model")
    model=out/(label+".txt")
    with model.open("x") as f:
        print("fogitos-fixed-departure-v1",*(format(w,".17g") for w in weights),file=f)
    wrapper=out/(label+".sh")
    with wrapper.open("x") as f:
        f.write("#!/bin/sh\nexport FOW_RESEARCH_RESPONSE_ACTOR="+shlex.quote(str(model))+"\nexec "+shlex.quote(str(out/"actor"))+' "$@"\n')
    wrapper.chmod(0o700)
    return wrapper


def qualify(plan, out, initial):
    rows={"a2a3":[1,0,0,0,0,0,0], "b2b3":[0,-.05,.3,0,.2,.02,.4], "c2c3":[0,-.09,0,.2,0,.04,.2]}
    w=np.array([0.,0.,.08,-.09,.21,-.5,.02])
    for m in rows:
        prob,grad=policy(rows,w,m,"a2a3")
        for k,d in enumerate(np.eye(7)*1e-5):
            numeric=(np.log(policy(rows,w+d,m,"a2a3")[0])-np.log(policy(rows,w-d,m,"a2a3")[0]))/2e-5
            assert abs(grad[k]-numeric)<1e-8
    assert abs(sum(policy(rows,w,m,"a2a3")[0] for m in rows)-1)<1e-12
    parity=activated=0
    for i, fixture in enumerate(plan["fixtures"]):
        rec=json.loads((ROOT/fixture["input"]).read_text())
        packet={k:rec[k] for k in ("ownMoves","privateWire")}
        args=SimpleNamespace(brain=out/"native",engine=ROOT/plan["engine"],seed=plan["contractSeed"]+i,rounds=8)
        a=replay(args,fixture["side"],packet)
        args.brain=out/"actor"
        b=replay(args,fixture["side"],packet)
        for native,disabled in zip(a,b,strict=True):
            assert all(native[k]==disabled[k] for k in ("choice","positions","iterations","expansions","strategy","rootWorlds"))
            parity+=1
        args.brain=initial
        row=replay(args,fixture["side"],packet)[-1]
        if "sparringFeatures" in row:
            _,_,s,_=distribution(row["sparringFeatures"],np.zeros(7),row["sparringNative"])
            assert abs(s-row["responseLeftProbability"])<1e-8 and row["sparringNative"]==a[-1]["choice"]
            activated+=1
    return dict(defaultOffTurns=parity,gradientFiniteDifferenceChecks=21,activePriorFixtures=activated)


def verified_game(plan, out, spec, wrapper, w):
    # The pinned match harness independently audits legal actions, clock, trace,
    # private probabilities and gradients. The enclosing worker binds this policy for the entire cohort.
    result=parent.play(plan,out,spec,wrapper,w)
    with gzip.open(out/spec["id"]/"game.json.gz","rt") as f:
        trace=json.load(f)["trace"]
    changed=[]
    for row in trace[spec["side"]::2]:
        if "responseDepartDraw" not in row: continue
        native=row["sparringNative"]; features=row["sparringFeatures"]
        left,right,prob,_=distribution(features,w,native)
        expected = native if row["responseDepartDraw"]>=.25 else left if row["responseAltDraw"]<prob else right
        assert row["move"]==expected and abs(prob-row["responseLeftProbability"])<1e-8
        changed.append(expected!=native)
    assert len(changed)==result["eligible"] and sum(changed)==result["switched"]
    return result


def grade(validation, out, trained, plan):
    by_arm={a:[r for r in validation if r["arm"]==a] for a in ("native","initial","trained")}
    keys=("games","points","forfeits","eligible","departed")
    scores={arm:dict(zip(keys,(len(rr),sum(r["points"] for r in rr),sum(bool(r["outcome"]["failedSide"]) for r in rr),
                              sum(r["eligible"] for r in rr),sum(r["switched"] for r in rr)))) for arm,rr in by_arm.items()}
    shifts=[]; rank_changes=0
    for r in by_arm["initial"]:
        with gzip.open(out/r["id"]/"game.json.gz","rt") as f:trace=json.load(f)["trace"]
        for row in trace[r["side"]::2]:
            if "sparringFeatures" not in row:continue
            m=row["sparringFeatures"];n=row["sparringNative"]
            fit=distribution(m,trained,n)[2]
            prior=distribution(m,np.zeros(7),n)[2]
            shifts.append(abs(fit-prior));rank_changes+=int((fit>.5)!=(prior>.5))
    paired={}
    for r in validation:
        d=paired.setdefault(r["seed"],{})
        d[r["arm"]]=d.get(r["arm"],0)+r["points"]
    delta=np.array([r["trained"]-r["initial"] for _,r in sorted(paired.items())])
    boot=np.random.default_rng(plan["bootstrapSeed"]).choice(delta,size=(10000,len(delta))).mean(axis=1)/2
    lower=float(np.quantile(boot,.1))
    effect=float(np.mean(shifts)) if shifts else 0.
    qualifies=(scores["trained"]["points"]>=scores["native"]["points"] and delta.sum()>=2.
               and lower>0. and effect>=.05 and len(shifts)>=40 and all(s["forfeits"]==0 for s in scores.values()))
    return dict(validation=scores,conditionalShift=effect,reordered=int(rank_changes),scoredMenus=len(shifts),
                pairedPointDelta=delta.tolist(),oneSided90Lower=lower,qualifiesForLinux=bool(qualifies))


def run(path):
    plan=json.loads(path.read_text());out=ROOT/plan["output"]
    for name,pin in plan["pins"].items():assert digest(ROOT/name)==pin,name
    out.mkdir(exist_ok=False);shutil.copyfile(path,out/"protocol.json")
    try:
        build(plan,out);w=np.zeros(7);initial=freeze(out,"initial",w);wrapper=initial
        parent.save(out/"contract.json",qualify(plan,out,initial))
        parent.save(out/"artifacts.json",dict(actor=digest(out/"actor"),native=digest(out/"native")))
        training=[]
        with patch.object(parent,"policy",policy), ThreadPoolExecutor(max_workers=plan["workers"]) as pool:
            for b in range(plan["batches"]):
                steps=[s for s in plan["training"] if s["batch"]==b]
                results=list(pool.map(lambda s:verified_game(plan,out,s,wrapper,w),steps))
                training.extend(results)
                if any(r["outcome"]["failedSide"] for r in results):raise ValueError("Training forfeit: review all affected games")
                update=np.mean([(r["points"]-.5)*np.array(r["gradient"]) for r in results],axis=0)
                w=w+.4*update/max(1.,np.linalg.norm(update))
                wrapper=freeze(out,f"trained-{b+1}",w)
                parent.save(out/f"update-{b+1}.json",dict(weights=w.tolist(),gradient=update.tolist(),
                             games=[r["id"] for r in results],frozenModel=digest(out/f"trained-{b+1}.txt")))
            if sum(r["switched"] for r in training)<24:raise ValueError("Too few tactical deviations to train")
            arms=dict(native=(out/"native",np.zeros(7)),initial=(initial,np.zeros(7)),trained=(wrapper,w))
            validation=list(pool.map(lambda s:verified_game(plan,out,s,*arms[s["arm"]]),plan["validation"]))
        summary=grade(validation,out,w,plan)
        summary.update(trainingGames=len(training),trainingPoints=sum(r["points"] for r in training),
                       trainingEligible=sum(r["eligible"] for r in training),trainingDepartures=sum(r["switched"] for r in training),
                       modelSha256=digest(out/f"trained-{plan['batches']}.txt"),scope="Fixed-work Mac discovery, no promotion.")
        parent.save(out/"summary.json",summary);print(json.dumps(summary),flush=True)
    except BaseException as exc:
        parent.save(out/"failure.json",dict(error=repr(exc)))
        raise


if __name__=="__main__":
    with compute_slot("v6 fixed-rate sparring comparison"):
        run(Path(sys.argv[1]).resolve())

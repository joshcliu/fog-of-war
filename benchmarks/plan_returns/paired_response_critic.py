"""Fit private continuation values to matched interventions and evaluate inside frozen reply search."""
from collections import Counter,defaultdict
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from itertools import combinations
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]

import numpy as np
from scipy.optimize import minimize
from scipy.special import expit
from referee import observation, outcome, fow_moves, position_key
from benchmarks.branch_iteration.multifidelity_worlds import archived_points, private_worlds
from benchmarks.compute_slot import compute_slot
from benchmarks.correction_returns.branch import position
from benchmarks.plan_returns.native_response_study import checkpoint,cohorts
from benchmarks.submission_composition.study import read,save,sha
from research.full_menu_player import private_view
from research.native_response_search import Sightings, private_features, search

PLAN=ROOT/"benchmarks/plans/paired-continuation-critic-2026-11-16-v1.json"
BASE=ROOT/"results/local-native-response-expectation-2026-11-16-v1"
TRAIN=ROOT/"results/local-private-set-ranker-2026-11-16-v1/training-rows.json"


def catalogue():
    reserved=set()
    for q,_ in cohorts().values():
        for c in q["cases"].values():
            reserved.add(tuple(r["move"] for r in read(ROOT/q["discovery"]/c["id"]/"prefix.json")[:8]))
    by_study=defaultdict(set)
    for r in read(TRAIN):
        by_study[r["study"]].add(r["id"])
    groups=[]
    excluded=Counter()
    for name,ids in sorted(by_study.items()):
        if name=="sketch5-observation-planner-returns-2026-11-15-v1":
            excluded["heldOutStudy"]+=len(ids)
            continue
        p=read(ROOT/"benchmarks/plans"/(name+".json"))
        for c in p["cases"].values():
            if c["id"] not in ids:
                continue
            origin=ROOT/p["discovery"]/c["id"]
            opening=tuple(r["move"] for r in read(origin/"prefix.json")[:8])
            if opening in reserved or len(opening)<8:
                excluded["sharedOrShortOpening"]+=1
                continue
            jobs=[j for j in p["jobs"] if j["parent"]==c["index"]]
            groups.append((name,c["index"],opening,jobs))
    return groups,excluded


@lru_cache(maxsize=None)
def source(name):
    return read(ROOT/"benchmarks/plans"/(name+".json"))


def load_group(spec):
    name,idx,family,jobs=spec
    p=source(name); c=p["cases"][str(idx)]
    root,ledger,clocks,private=position(p,c)
    side=root.turn
    history=Sightings.initial()
    for view in private[c["side"]]["observations"]:
        history=history.updated(private_view(view,side))
    output=defaultdict(dict)
    hashes={}
    for j in jobs:
        folder=ROOT/p["output"]/f"branch-{j['index']:04d}"
        r=read(folder/"result.json")
        assert r["job"]==j and r["status"]=="complete"
        b=root.copy(stack=False);counts=ledger.copy();clock=clocks.copy();state=history
        x=None;fixed=None
        moves=folder/"moves.jsonl";n=0
        with moves.open() as stream:
            for n,line in enumerate(stream,1):
                entry=json.loads(line);m=entry["move"];who=int(not b.turn)
                assert m in {a.uci() for a in fow_moves(b)} and 0<=entry["elapsed"]<clock[who]
                if n==1:
                    assert m==c["actions"][j["action"]] and entry["source"]=="forced"
                clock[who]+=2.-entry["elapsed"]
                assert clock==entry["clocks"]
                b.push_uci(m);counts[position_key(b)]+=1
                if n<=2:
                    end=outcome(b,counts)
                    if end is None:
                        view=private_view(observation(b,side),side);state=state.updated(view)
                        if n==2:
                            x=private_features(view,state)
                    else:
                        fixed=.5 if end[0]=="1/2-1/2" else float((end[0]=="1-0")==side)
        assert outcome(b,counts)==(r["result"],r["reason"]) and clock==r["clocks"] and n==r["plies"]
        y=.5 if r["result"]=="1/2-1/2" else float((r["result"]=="1-0")==side)
        assert (x is None)==(fixed is not None) and (fixed is None or y==fixed)
        cell=output[(j["opponent"],j["repeat"])]
        assert j["action"] not in cell
        cell[j["action"]]=(x,fixed,y)
        hashes[j["index"]]=[sha(moves),sha(folder/"result.json")]
    assert all(set(d)==set(range(len(c["actions"]))) for d in output.values())
    return family,name,c["id"],dict(output),hashes


def training_arrays(records,base):
    counts=Counter(r[0] for r in records)
    assert len(counts)>=24
    x=[];actual=[];fixed=[];pairs=[];weights=[]
    for fam,_,_,cells,_ in records:
        defenders=Counter(opp for opp,_ in cells)
        for (opp,_),acts in cells.items():
            indices=[]
            for features,immediate,points in acts.values():
                indices.append(len(x))
                x.append(features if features is not None else base.center)
                actual.append(points);fixed.append(np.nan if immediate is None else immediate)
            action_pairs=list(combinations(indices,2))
            assert action_pairs
            weight=1/(len(counts)*counts[fam]*len(defenders)*defenders[opp]*len(action_pairs))
            pairs.extend(action_pairs);weights.extend([weight]*len(action_pairs))
    z=np.column_stack((np.ones(len(x)),(np.array(x)-base.center)/base.scale))
    assert np.isclose(sum(weights),1)
    return z,np.array(fixed),np.array(actual),np.array(pairs).T,np.array(weights)


def fit(args,base,paired):
    z,fixed,y,(a,b),w=args
    logit=z@base.value_weights
    mask=np.isfinite(fixed)
    def objective(theta):
        p=expit(logit+z@theta)
        v=np.where(mask,fixed,p)
        slope=np.where(mask,0.,p*(1.-p))
        if paired:
            err=(v[a]-v[b])-(y[a]-y[b])
            data=w@(err**2)
            grad=np.bincount(a,weights=2*w*err,minlength=len(y))-np.bincount(b,weights=2*w*err,minlength=len(y))
        else:
            mass=(np.bincount(a,weights=w,minlength=len(y))+np.bincount(b,weights=w,minlength=len(y)))/2
            err=v-y
            data=mass@(err**2);grad=2*mass*err
        return data+.025*theta@theta,z.T@(grad*slope)+.05*theta
    f=minimize(objective,np.zeros(z.shape[1]),jac=True,method="L-BFGS-B",options={"maxiter":100})
    assert f.success,f.message
    return f.x,float(f.fun)


def decisions(job):
    c,origin,trace,files,seed=job
    worlds,_=private_worlds(origin,trace,c)
    private=read(origin);side=c["side"]=="white";s=Sightings.initial()
    for view in private["observations"]:
        s=s.updated(private_view(view,side))
    native=c["policy"]["native"]
    actions=[native,*sorted(set(c["actions"])-{native})]
    first={};values={}
    for arm,file in files.items():
        model=checkpoint(file)
        v,_,_=search(worlds,actions,s,side,model,np.random.default_rng(seed))
        first[arm]=actions[np.argmax(v[1])]
        values[arm]=v[1].tolist()
    return dict(id=c["id"],index=c["index"],native=native,actions=actions,first=first,values=values,
                privateHash=sha(origin),traceHash=sha(trace))


def main():
    p=read(PLAN);out=ROOT/p["output"]
    with compute_slot("train and evaluate a matched counterfactual continuation critic"):
        out.mkdir(exist_ok=False)
        groups,excluded=catalogue()
        save(out/"training-cases.json",dict(groups=[[n,i,list(f)] for n,i,f,_ in groups],excluded=excluded))
        with ProcessPoolExecutor(max_workers=4) as workers:
            records=list(workers.map(load_group,groups))
        save(out/"pins.json", dict(sources={str(k.relative_to(ROOT)):sha(k) for k in
              (Path(__file__),BASE/"checkpoint.npz",PLAN,TRAIN,ROOT/"research/native_response_search.py")},
              games={n+"/"+key:h for _,n,key,_,h in records}))
        basefile=BASE/"checkpoint.npz";base=checkpoint(basefile)
        data=training_arrays(records,base);fitfiles={};loss={}
        for arm in ("paired","absolute"):
            theta,loss[arm]=fit(data,base,arm=="paired")
            fitfiles[arm]=out/(arm+".npz")
            with np.load(basefile,allow_pickle=False) as frozen:
                weights={k:frozen[k] for k in frozen.files}
            weights["value"]=weights["value"]+theta
            with fitfiles[arm].open("xb") as f:
                np.savez_compressed(f,**weights)
        save(out/"fit.json",dict(cases=len(records),families=len(set(r[0] for r in records)),branches=len(data[2]),
                                 pairs=len(data[4]),loss=loss,weightHashes={k:sha(f) for k,f in fitfiles.items()}))
        all_rows={}
        for number,(panel,(plan,specs)) in enumerate(cohorts().items()):
            jobs=[]
            for c in plan["cases"].values():
                origin=ROOT/plan["discovery"]/c["id"]/(c["side"]+"-private.json")
                trace=ROOT/specs[c["id"]]["directory"]/"opponent.jsonl"
                jobs.append((c,origin,trace,fitfiles,195830003+number*10000+c["index"]))
            with ProcessPoolExecutor(max_workers=4) as workers:
                rows=list(workers.map(decisions,jobs))
            for r in rows:
                parent=read(BASE/panel/(r["id"]+".json"))
                assert all(parent[k]==r[k] for k in ("native","privateHash","traceHash","actions"))
                r["first"]["frozen"]=parent["first"]["integrated"]
            save(out/(panel+".json"),rows)
            all_rows[panel]=rows,plan
        save(out/"sealed.json",{k:[r["first"] for r in rows] for k,(rows,_) in all_rows.items()})
        results={k:archived_points(rows,plan) for k,(rows,plan) in all_rows.items()}
        switches={k:sum(r["first"]["paired"]!=r["native"] for r in rows) for k,(rows,_) in all_rows.items()}
        gate=(switches["fresh"]>=4 and all(v["points"]["paired"]>max(v["points"][a] for a in ("native","absolute","frozen"))
              for v in results["fresh"].values()) and sum(v["points"]["paired"]-v["points"]["native"]
              for v in results["historical"].values())>=0)
        save(out/"review.json",dict(results=results,switches=switches,eligibleForFreshGames=gate,seal=sha(out/"sealed.json")))
        print(json.dumps(results))


if __name__=="__main__":
    main()

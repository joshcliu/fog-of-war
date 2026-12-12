"""Independently replay full-policy assignments and re-estimate the held-out selection result."""
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]

import chess
import numpy as np
from referee import observation
from benchmarks.branch_iteration.audit_planner_returns import wire_check
from benchmarks.compute_slot import compute_slot
from benchmarks.correction_returns.branch import position
from benchmarks.plan_returns.whole_policy import private_features
from benchmarks.submission_composition.study import read,save,sha

PROTOCOL=ROOT/"benchmarks/plans/whole-policy-return-audit-2026-11-16-v1.json"
POLICIES=("release","misty-resolve")


@lru_cache(maxsize=1)
def setup():
    spec=read(PROTOCOL)
    p=read(ROOT/"benchmarks/plans"/(spec["source"]+".json"))
    folder=ROOT/p["output"]
    assert read(folder/"protocol.json")==p and read(folder/"review.json")["games"]==len(p["jobs"])==384
    return p,folder


def check(index):
    p,root=setup();j=p["jobs"][index]
    c=p["cases"][str(j["parent"])]
    assert c["side"]!=c["focalSide"] and j["index"]==index
    folder=root/f"branch-{index:04d}"
    sources=wire_check(p,root,j)
    for offset,seat in enumerate(("white","black")):
        cmd=read(folder/seat/"command.json")
        assert int(cmd[cmd.index("--seed")+1])==j["seed"]+offset
        is_resolve=seat==c["focalSide"] and j["opponent"]=="misty-resolve"
        assert ("--resolve-throughout" in cmd)==is_resolve
        program="resolve_actor.py" if is_resolve else "actor_v3.py"
        assert any(Path(elem).name==program for elem in cmd)
    r=read(folder/"result.json")
    side=c["focalSide"]=="white"
    score=.5 if r["result"]=="1/2-1/2" else float((r["result"]=="1-0")==side)
    moves=[json.loads(l)["move"] for l in (folder/"moves.jsonl").read_text().splitlines()]
    b,_,_,_=position(p,c)
    b.push_uci(moves[0]);assert b.turn==side
    start_view=observation(b,side)
    for m in moves[1:-1]:
        b.push_uci(m)
    hidden=None
    if len(moves)>1 and r["reason"]=="King capturable":
        last_side=b.turn
        pre=observation(b,last_side)
        b.push_uci(moves[-1])
        attackers=b.attackers(not last_side,b.king(last_side))
        assert attackers
        hidden=all(pre[s]=="?" for s in attackers)
    return dict(index=index,parent=j["parent"],repeat=j["repeat"],seed=j["seed"],policy=j["opponent"],side=c["focalSide"],
                points=score,plies=len(moves),moves=moves,firstView=start_view,sources=dict(sources),ending=r["reason"],
                lastAttackersHidden=hidden)


def main():
    spec=read(PROTOCOL);p,folder=setup()
    out=ROOT/spec["output"]
    with compute_slot("independent 384-branch whole-policy replay and held-out fit"):
        out.mkdir(exist_ok=False)
        cases=list(p["cases"].values());groups=set()
        for c in cases:
            d=ROOT/p["discovery"]/c["id"]
            own=read(d/"decision-private.json")
            assert c["features"]==private_features(own["observations"],c["focalSide"]=="white")
            import hashlib
            origin=tuple(m["move"] for m in read(d/"prefix.json")[:8])
            assert c["opening"]==hashlib.sha256(" ".join(origin).encode()).hexdigest() and origin not in groups
            groups.add(origin)
        with ProcessPoolExecutor(max_workers=4) as workers:
            rows=list(workers.map(check,range(len(p["jobs"])),chunksize=3))
        lookup={(r["parent"],r["policy"],r["repeat"]):r for r in rows}
        assert len(lookup)==384
        scores=np.empty((96,2,2));contrasts=[]
        for c in cases:
            i=c["index"]
            for repeat in range(2):
                a,b=(lookup[i,policy,repeat] for policy in POLICIES)
                assert a["seed"]==b["seed"] and a["firstView"]==b["firstView"] and a["moves"][0]==b["moves"][0]
                scores[i,:,repeat]=[a["points"],b["points"]]
                first=next((k for k,(m,n) in enumerate(zip(a["moves"],b["moves"])) if m!=n),None)
                if c["split"]=="test":
                    contrasts.append(dict(id=c["id"],side=c["focalSide"],ply=c["ply"]+1,repeat=repeat,
                            indices=[a["index"],b["index"]],points=scores[i,:,repeat].tolist(),
                            firstDifferentSuffixPly=first, firstDifferentMoves=[z["moves"][first] for z in (a,b)] if first is not None else None,
                            lastAttackersHidden=[a["lastAttackersHidden"],b["lastAttackersHidden"]]))
        matrix=np.asarray([c["features"] for c in cases])
        train=np.array([c["split"]=="train" for c in cases]);test=~train
        x=(matrix-matrix[train].mean(0))/matrix[train].std(0).clip(.1)
        x=np.column_stack((np.ones(len(x)),x))
        y=(scores[train,1]-scores[train,0]).mean(1)
        penalty=np.eye(x.shape[1])[1:]*np.sqrt(len(y)*.25)
        w=np.linalg.lstsq(np.vstack((x[train],penalty)),np.r_[y,np.zeros(len(penalty))],rcond=None)[0]
        assert np.allclose(w,read(folder/"router.json")["weights"],rtol=1e-9,atol=1e-10)
        held=scores[test]; decisions=(x[test]@w>0).astype(int)
        selected=held[np.arange(len(held)),decisions,:].sum(1)
        deltas=selected[:,None]/2-held.mean(2)
        draws=np.random.default_rng(p["bootstrapSeed"]).integers(len(held),size=(10000,len(held)))
        interval=np.quantile(deltas[draws].mean(1),[.025,.975],axis=0)
        remote=read(folder/"review.json")
        assert np.allclose(interval,remote["paired95"]) and sum(decisions)==remote["choseResolve"]
        assert np.allclose(held.sum((0,2)),remote["byPhase"]["test"]) and sum(selected)==remote["heldOutPoints"]
        assert bool((interval[0]>0).all() and 0<sum(decisions)<len(held))==remote["eligibleForFreshFullGames"]
        repeat_choice=held[:,1,:]>held[:,0,:]
        cross=sum(held[np.arange(len(held)),repeat_choice[:,1-r].astype(int),r].sum() for r in range(2))
        table={}
        held_cases=[c for c in cases if c["split"]=="test"]
        for color in ("white","black"):
            for phase in ("early","later"):
                mask=[c["focalSide"]==color and (c["ply"]+1<20)==(phase=="early") for c in held_cases]
                table[color+"-"+phase]=dict(games=int(sum(mask)*2),constant=held[mask].sum((0,2)).tolist(),
                                           selector=float(selected[mask].sum()))
        save(out/"heldout-pairs.json",contrasts)
        save(out/"review.json",dict(provenance=sha(PROTOCOL),remote=sha(folder/"review.json"),
                games=len(rows),plies=sum(r["plies"] for r in rows),exits=2*len(rows),endings=Counter(r["ending"] for r in rows),
                testDenominator=2*len(held),nativeAndResolve=held.sum((0,2)).tolist(),selector=sum(selected),
                choseResolve=int(sum(decisions)),paired95=interval.tolist(),earlyAndLater=table,
                otherSeedOracle=cross,oppositeNonzeroRepeatAdvantage=int(np.sum(np.prod(held[:,1,:]-held[:,0,:],axis=1)<0)),
                passForProspective=remote["eligibleForFreshFullGames"]))


if __name__=="__main__":
    main()

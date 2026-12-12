"""Spend the same opening grant before or after choosing. Fork both private seats."""
from collections import Counter, defaultdict
from contextlib import ExitStack
import json
import os
from pathlib import Path
import random
import sys
import time
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.v8_before_commit import build as builder
from benchmarks.v8_exchange_plan import study as batch

parent, forks, live, shared = batch.parent, batch.forks, batch.live, batch.shared
CANDIDATE = dict(FOGITOS_EXACT_BELIEF="1", FOGITOS_TARGET_256="1", FOGITOS_ADD_128="0",
                 FOGITOS_FRESH_GROWTH="joint", FOGITOS_OPENING_CARRY="prepared")


def launch_seats(plan, spec, scope):
    seats = []
    for side in (0, 1):
        focal = side == spec["side"]
        actor = plan["output"] if focal else plan["baseLaboratory"]
        cfg = SimpleNamespace(brain=str(ROOT/actor/"brain"), engine=str(ROOT/plan["stockfish"]),
                              role="candidate", seed=spec["seed"]+1000000*side, rounds=0,
                              laboratory=True, metrics=None)
        env = CANDIDATE | {"FOGITOS_PLAN_TURN":str(spec["turn"])} if focal else {}
        with patch.dict(os.environ,env):
            seat = live.Seat(live.CONTROL,cfg,"wb"[side])
        scope.callback(seat.close)
        seats.append(seat)
    return seats


def signature(rows):
    return [(row["seq"],row["workers"]) for row in rows]


def fork_decision(plan,spec,game,seats,row,dest):
    side, seed = spec["side"],spec["seed"]+100
    native = row["move"]
    receipts, times, probes, arms = {}, {}, {}, {}
    order = ["after","before"]
    random.Random(seed).shuffle(order)
    with ExitStack() as scope:
        for arm in order:
            copies, receipts[arm] = live.clone(seats,scope,side,native)
            arms[arm] = copies
            start = time.monotonic()
            r = forks.lab(copies[side].workers[0],f"LABPLAN {arm} {native} {seed} {plan['seconds']}")
            times[arm] = time.monotonic()-start
            assert r["native"] == native
            probes[arm] = r
        assert signature(receipts["before"]) == signature(receipts["after"])
        assert probes["after"]["selected"] == native
        selected = probes["before"]["selected"]
        changed = selected != native
        if changed:
            assert probes["before"]["pairedDraws"] >= 8 and selected==probes["before"]["alternative"]
        charge = max(plan["seconds"],*times.values())
        assert game.clocks[side]>charge
        game.clocks[side] -= charge
        clocks = game.clocks.copy()
        clocks[side] += 2.
        case = dict(postDecisionClocks=clocks)
        paths = [("after","after",native),("before","before",selected)]
        if changed:
            paths.append(("moveOnly","after",selected))
        random.Random(seed+1).shuffle(paths)
        shared.save(dest/"preparation.json",dict(order=order,signatures=receipts,probes=probes,
                    times=times,charge=charge,clocks=clocks))
        results = {}
        for tag,arm,move in paths:
            results[tag] = forks.continuation(game,arms[arm],case,move,seed+200,dest,tag,False)
        # Replay frames serialize both clocks to six decimal places. The live fork
        # helper separately verifies the underlying unrounded referee charges.
        recorded_clocks = [round(c,6) for c in clocks]
        assert all(x["postDecisionClocks"]==recorded_clocks for x in results.values())
        assert all(x["probes"]==results["after"]["probes"] for x in results.values())
        if changed:
            assert signature(results["after"]["snapshot"])==signature(results["moveOnly"]["snapshot"])
        shared.save(dest/"continuations.json",results)
    return dict(enrolled=True, changed=changed, native=native, selected=selected, probes=probes,
                seconds=times, outcomes={tag:r["outcome"] for tag,r in results.items()})


def run_origin(plan,index,dest):
    spec = plan["origins"][index]
    game = live.Game()
    target = 2*(spec["turn"]-1)+spec["side"]
    record = dict(index=index,block=spec["block"],side=spec["side"],ply=target)
    with ExitStack() as scope:
        seats = launch_seats(plan,spec,scope)
        for ply in range(target+1):
            early = live.end(game)
            if early:
                break
            if ply<len(spec["opening"]):
                assert seats[game.seat].gen.send("prefix "+spec["opening"][ply]) is None
            row,early = live.decide(game,seats)
            if early:
                break
            if ply<len(spec["opening"]):
                assert row["move"]==spec["opening"][ply] and row["decisionSource"]=="prefix"
            if ply==target:
                live.log_game(dest,"prefix",game,dict(result="*",reason="preparation boundary"))
                shared.save(dest/"decision.json",row)
                if (row.get("planBoundary") and row["decisionSource"]=="search" and game.clocks[game.seat]>=12
                        and all(s.context is not None for s in seats)):
                    return record | fork_decision(plan,spec,game,seats,row,dest)
                return record | dict(enrolled=False,reason="unavailable private decision, clock or snapshot")
            early=live.commit(game,row)
            if early:
                break
        assert early
        live.log_game(dest,"prefix",game,early)
        return record | dict(enrolled=False,reason=early["reason"],outcome=early)


def qualify(plan,dest):
    # Verify the deployed opponent's forkable twin and the candidate's default-off path.
    case=parent.example(plan)
    def replay(binary):
        with ExitStack() as scope:
            _,_,rows=forks.replay_private_prefix(plan,case,binary,4,scope)
            return rows
    release=replay(ROOT/plan["frozenExperiment"]/"brain")
    assert release==replay(ROOT/plan["baseLaboratory"]/"brain")
    assert release==replay(ROOT/plan["output"]/"brain")
    with ExitStack() as scope:
        game,seats,rows=forks.replay_private_prefix(plan,case,ROOT/plan["output"]/"brain",4,scope)
        move=rows[-1]["choice"]
        parent.compare(game,seats,dict(native=move,defense=move),plan["qualificationSeed"],dest,True)
        for mode in ("before","after"):
            with ExitStack() as sub:
                arm,_=live.clone(seats,sub,1,move)
                r=forks.lab(arm[1].workers[0],f"LABPLAN {mode} {move} 31527 0.6")
                assert r["native"]==move
                if mode=="before":
                    assert r.get("pairedDraws",0)>=8 and "alternativeValue" in r
                else:
                    assert r["selected"]==move and r.get("preparedAction")==move
                shared.save(dest/(mode+".json"),r)
    return dict(parity=True,identicalContinuations=True,privatePlan=True)


def points(outcome,side):
    return ({"1-0":1.,"0-1":0.,"1/2-1/2":.5} if side==0 else batch.POINTS)[outcome["result"]]


def summarize(rows,plan):
    enrolled=[r for r in rows if r["enrolled"]]
    failures=[]
    values=defaultdict(list)
    transitions=Counter()
    totals=Counter()
    for r in rows:
        for arm,o in r.get("outcomes",{"prefix":r.get("outcome",{})}).items():
            if o.get("failedSide"): failures.append([r["index"],arm,o])
        delta=action=0.
        if r["enrolled"]:
            scores={k:points(o,r["side"]) for k,o in r["outcomes"].items()}
            for k in ("before","after"):totals[k]+=scores[k]
            delta=scores["before"]-scores["after"]
            if r["changed"]:
                a,b=scores["after"],scores["moveOnly"]
                action=b-a
                transitions[f"{a:g} to {b:g}"]+=1
        values[r["block"]].append((delta,action))
    assert all(len(v)==2 for v in values.values())
    means=[[sum(row[i] for row in block)/2 for i in (0,1)] for block in values.values()]
    rng=random.Random(plan["bootstrapSeed"])
    samples=[[],[]]
    for _ in range(10000):
        sample=rng.choices(means,k=len(means))
        for i in (0,1):samples[i].append(sum(x[i] for x in sample)/len(sample))
    ci=[[sorted(s)[249],sorted(s)[9749]] for s in samples]
    changed=sum(r["changed"] for r in enrolled)
    return dict(origins=len(rows),enrolled=len(enrolled),changed=changed,points=dict(totals),
                changedMoveTransitions=dict(transitions),forfeits=failures,
                meanPointGainPerOrigin=[sum(v[i] for v in means)/len(means) for i in (0,1)],
                paired95=dict(wholePolicy=ci[0],moveOnly=ci[1]),eligibleForFreshMatch=(
                    len(rows)==64 and len(enrolled)>=32 and changed>=12 and min(ci[0][0],ci[1][0])>0 and not failures))

if __name__=="__main__":
    path=Path(sys.argv[1]).resolve()
    p=forks.read(path);out=ROOT/p["output"]
    if len(sys.argv)==2:
        with forks.compute_slot(p["id"]), patch.object(batch.method,"build",builder.build), \
             patch.object(batch,"__file__",__file__), patch.object(batch,"summarize",summarize):
            batch.run(p,path,out)
    else:
        parent.configure(p)
        stage,index=sys.argv[2],int(sys.argv[3])
        dest=out/stage/str(index)
        result=qualify(p,dest) if stage=="qualification" else run_origin(p,index,dest)
        shared.save(dest/"receipt.json",result)

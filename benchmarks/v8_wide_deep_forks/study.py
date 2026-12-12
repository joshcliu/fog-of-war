"""One opening intervention on two copies of the live tree and private supervisors."""
from collections import Counter
from contextlib import ExitStack
from copy import deepcopy
from pathlib import Path
import random
import sys
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.v6_live_forks.controller import Seat, copy_worker
from benchmarks.v8_before_commit import study as base
from benchmarks.v8_wide_deep_forks import build as builder, lanes

batch, forks, live, shared = base.batch, base.forks, base.live, base.shared
ARMS = ("wide","deep")


def fork_arm(seats, side, native, arm, seed, scope):
    """Fork all four native workers at quiescence and deliver the chosen feedback."""
    actors, signatures = [], []
    for i, seat in enumerate(seats):
        seq, previous = seat.context
        workers, receipts = [], []
        for worker in seat.workers:
            child, receipt = copy_worker(worker)
            scope.callback(child.close)
            workers.append(child)
            receipts.append(receipt["signature"])
        signatures.append((seq,previous,receipts))
        if i==side:
            assert previous==native
            start=time.monotonic()
            probe=forks.lab(workers[0],f"LABWIDTHDEPTH {arm} {native} {seed}")
            duration=time.monotonic()-start
            assert probe["native"]==native and probe["deep"]==(arm=="deep")
            assert arm=="deep" or probe["followupMenus"]==0
            previous=probe["selected"]
        actor=Seat(seat.function,seat.args,seat.side,workers,(seq,previous))
        scope.callback(actor.close)
        actors.append(actor)
    return actors, signatures, probe, duration


def compare(plan, game, seats, native, seed, dest, fixed=False):
    side=game.seat
    order=list(ARMS)
    random.Random(seed).shuffle(order)
    probes, elapsed, signatures, arms, streams, outcomes = {}, {}, {}, {}, {}, {}
    with ExitStack() as scope:
        for arm in order:
            actors, signatures[arm], probes[arm], elapsed[arm]=fork_arm(seats,side,native,arm,seed,scope)
            arms[arm]=actors
        assert signatures["wide"]==signatures["deep"]
        for arm in ARMS:
            streams[arm]=batch.streams(arms[arm],seed+100)
        assert streams["wide"]==streams["deep"]
        # Keep the idle prefix workers alive so every fork remains under the RSS watchdog.
        charge=max(plan["seconds"],*elapsed.values())
        common_clocks=game.clocks.copy()
        common_clocks[side]-=charge
        receipt=dict(order=order,sourceSignatures=signatures["wide"],streams=streams,
                     probes=probes,elapsed=elapsed,charge=charge,before=game.clocks,afterCharge=common_clocks)
        shared.save(dest/"fork.json",receipt)
        random.Random(seed+1).shuffle(order)
        for arm in order:
            lane_game=deepcopy(game)
            lane_game.clocks=common_clocks.copy()
            actors=arms[arm]
            move=probes[arm]["selected"]
            assert actors[side].context[1]==move
            if common_clocks[side]<=0.:
                lane_game.clocks[side]=0.
                outcome=lane_game.forfeit("Time forfeit")
            else:
                outcome=live.commit(lane_game,{"move":move})
                assert not outcome, "probe returned illegal action"
                assert lane_game.frames[-1]["clocks"]==[round(x + (2 if i==side else 0),6)
                                                       for i,x in enumerate(common_clocks)]
                start=len(lane_game.trace)
                outcome=live.play(lane_game,actors,start+2)
                if len(lane_game.trace)==start+2 and not (outcome and outcome.get("failedSide")):
                    checked=actors[side].workers if actors[side].context is not None else actors[side].workers[1:]
                    assert all(forks.lab(worker,"LABACTUAL")=={"actual":move} for worker in checked)
                if outcome is None:
                    outcome=live.play(lane_game,actors,start+4 if fixed else 800)
            if outcome is None:
                assert fixed
                outcome=dict(result="*",reason="fixed-work check")
            live.log_game(dest,arm,lane_game,outcome)
            if not fixed:forks.audit_frames(dict(frames=lane_game.frames,**outcome),800)
            outcomes[arm]=outcome
            for actor in actors:actor.close()
    return dict(enrolled=True,probes=probes,elapsed=elapsed,charge=charge,
                changed=probes["deep"]["selected"]!=probes["wide"]["selected"],outcomes=outcomes)


def qualify(p,dest):
    example=base.parent.example(p)
    def replay(brain):
        with ExitStack() as scope:
            return forks.replay_private_prefix(p,example,brain,4,scope)[2]
    expected=replay(ROOT/p["frozenExperiment"]/"brain")
    assert expected==replay(ROOT/p["baseLaboratory"]/"brain")
    assert expected==replay(ROOT/p["output"]/"brain")
    with ExitStack() as scope:
        game,seats,rows=forks.replay_private_prefix(p,example,ROOT/p["output"]/"brain",4,scope)
        base.parent.compare(game,seats,dict(native=rows[-1]["choice"],defense=rows[-1]["choice"]),
                            p["qualificationSeed"],dest,True)
        pair=compare(p,game,seats,rows[-1]["choice"],p["qualificationSeed"]+1,dest,True)
    a,b=pair["probes"]["wide"],pair["probes"]["deep"]
    assert a["rootPaths"]==b["rootPaths"]>0 and a["replyMenus"]>0 and b["followupMenus"]>0
    assert min(a["completedUpdates"],b["completedUpdates"])>0
    return dict(releaseParity=True,identicalMoveFork=True,probes=pair["probes"])


def origin(p,index,dest):
    spec=p["origins"][index]
    game=live.Game()
    side=spec["side"]
    target=2*(spec["turn"]-1)+side
    rec=dict(index=index,side=side,block=spec["block"],targetPly=target)
    with ExitStack() as scope:
        seats=base.launch_seats(p,spec,scope)
        for ply in range(target+1):
            outcome=live.end(game)
            if outcome:break
            if ply<len(spec["opening"]):
                assert seats[game.seat].gen.send("prefix "+spec["opening"][ply]) is None
            row,outcome=live.decide(game,seats)
            if outcome:break
            if ply<len(spec["opening"]):assert row["move"]==spec["opening"][ply] and row["decisionSource"]=="prefix"
            if ply==target:
                assert side==game.seat and row["decision"]==spec["turn"]
                live.log_game(dest,"prefix",game,dict(result="*",reason="opening fork"))
                shared.save(dest/"decision.json",row)
                if (row["decisionSource"]=="search" and row.get("openingActive") and row.get("censusCovered",0)>0
                        and game.clocks[side]>=12 and all(seat.context is not None for seat in seats)):
                    return rec | compare(p,game,seats,row["move"],spec["seed"]+100,dest)
                return rec | dict(enrolled=False,reason="no eligible search, clock or private snapshot")
            outcome=live.commit(game,row)
            if outcome:break
    assert outcome
    live.log_game(dest,"prefix",game,outcome)
    return rec | dict(enrolled=False,reason=outcome["reason"],outcome=outcome)


def summarize(rows,p):
    blocks={};scores={a:0. for a in ARMS};changes=0
    transitions=Counter();failures=[];enrolled=deep_active=0
    for r in rows:
        delta=0
        if r["enrolled"]:
            enrolled+=1
            changes+=int(r["changed"])
            deep_active+=int(r["probes"]["deep"]["followupMenus"]>0 and r["probes"]["deep"]["completedUpdates"]>0)
            pts={a:base.points(r["outcomes"][a],r["side"]) for a in ARMS}
            for a in ARMS:scores[a]+=pts[a]
            delta=pts["deep"]-pts["wide"]
            transitions[f"{pts['wide']:g} to {pts['deep']:g}"]+=1
        for a,o in r.get("outcomes",{"prefix":r.get("outcome",{})}).items():
            if o.get("failedSide"):failures.append([r["index"],a,o])
        block=blocks.setdefault(r["block"],{})
        assert r["side"] not in block
        block[r["side"]]=delta
    assert len(rows)==len(p["origins"]) and all(set(v)=={0,1} for v in blocks.values())
    strata=[[sum(v.values())/2 for i,v in blocks.items() if i%2==parity] for parity in (0,1)]
    rng=random.Random(p["bootstrapSeed"])
    boot=sorted(sum(sum(rng.choices(s,k=len(s))) for s in strata)/len(blocks) for _ in range(10000))
    ci=[boot[249],boot[9749]]
    return dict(origins=len(rows),enrolled=enrolled,points=scores,changedMoves=changes,transitions=dict(transitions),
                deeperSearchUsed=deep_active,forfeits=failures,deltaPerScheduledOrigin=(scores["deep"]-scores["wide"])/len(rows),
                paired95=ci,eligibleForLargerTest=(enrolled>=24 and deep_active>=enrolled*.75 and ci[0]>0 and not failures))


if __name__=="__main__":
    path=Path(sys.argv[1]).resolve()
    plan=forks.read(path)
    out=ROOT/plan["output"]
    if len(sys.argv)==2:
        with (forks.compute_slot(plan["id"]),patch.object(batch,"__file__",__file__),
              patch.object(batch.method,"build",builder.build),patch.object(batch,"summarize",summarize),
              patch.object(shared.bounded,"run_logged",lanes.run_logged)):
            batch.run(plan,path,out)
    else:
        base.parent.configure(plan)
        stage,index=sys.argv[2],int(sys.argv[3])
        dest=out/stage/str(index)
        shared.save(dest/"receipt.json",qualify(plan,dest) if stage=="qualification" else origin(plan,index,dest))

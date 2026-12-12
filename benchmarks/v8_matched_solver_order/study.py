"""Change only when identical, pre-evaluated subtrees reach the solver."""
from collections import Counter
from contextlib import ExitStack
from pathlib import Path
from statistics import median
from unittest.mock import patch
import json
import random
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.v8_interleaved_opening import study as timed
from benchmarks.v8_matched_solver_order import build

previous, batch, forks, shared = timed.previous, timed.batch, timed.forks, timed.shared
ARMS = ("batch", "alternating")


def read_finished(worker, command):
    if worker.buf or worker.stopped:
        raise RuntimeError("expected idle fork worker")
    worker.send((command+"\n").encode())
    # The family watchdog reports process failure. A slow experiment never publishes a partial solve.
    line = worker.proc.stdout.readline()
    if not line:
        raise RuntimeError("worker exited during fixed work")
    return json.loads(line)


def compare(plan, game, seats, native, seed, dest, fixed=False):
    side = game.seat
    start = time.monotonic()
    layout = read_finished(seats[side].workers[0], f"LABORDERPLAN {seed}")
    preparation = time.monotonic()-start
    shared.save(dest/"common-plan.json",dict(layout=layout, plannerSeconds=preparation))
    if layout["menus"] < 8 or layout["followups"] == 0:
        return dict(enrolled=False,reason="insufficient common frontier",layout=layout)
    order = list(ARMS)
    random.Random(seed).shuffle(order)
    if fixed:
        order.append("batch-repeat")
    probes, elapsed, copies, signatures, streams = {}, {}, {}, {}, {}
    outcomes, replies = {}, {}
    with ExitStack() as scope:
        for arm in order:
            mode = "batch" if arm=="batch-repeat" else arm
            with patch.object(forks, "lab", read_finished):
                copies[arm], signatures[arm], probes[arm], elapsed[arm] = timed.fork_arm(
                    seats, side, native, mode, seed, scope)
            p=probes[arm]
            assert p["completedUpdates"]==64 and p["cfrNodeVisits"]>0 and p["valueNodeVisits"]>0
            for key in ("menus","children","fingerprint"):
                assert p[key]==layout[key]
        for arm in order:
            streams[arm]=batch.streams(copies[arm],seed+100)
        assert all(signatures[a]==signatures["batch"] and streams[a]==streams["batch"] for a in order)
        if fixed:
            assert probes["batch"]==probes["batch-repeat"], "identical-work negative control diverged"
            order.remove("batch-repeat")
            for seat in copies["batch-repeat"]:
                seat.close()
        shared.save(dest/"fork.json",dict(sourceSignatures=signatures["batch"], streams=streams,
                                          forkClocks=game.clocks, layout=layout, probes=probes, elapsed=elapsed))
        random.Random(seed+1).shuffle(order)
        for arm in order:
            outcomes[arm], replies[arm]=timed.play_arm(game,copies[arm],side,probes[arm]["selected"],
                                                      game.clocks,dest,arm,fixed)
            for seat in copies[arm]:
                seat.close()
    return dict(enrolled=True,layout=layout,plannerSeconds=preparation,elapsed=elapsed,probes=probes,
                outcomes=outcomes,replies=replies)


def qualify(plan, dest):
    parent=previous.base.parent
    case=parent.example(plan)
    def replay(brain):
        with ExitStack() as scope:
            return forks.replay_private_prefix(plan,case,brain,4,scope)[2]
    expected=replay(ROOT/plan["frozenExperiment"]/"brain")
    assert expected==replay(ROOT/plan["baseLaboratory"]/"brain")
    brain=ROOT/plan["output"]/"brain"
    assert expected==replay(brain)
    with ExitStack() as scope:
        game,seats,rows=forks.replay_private_prefix(plan,case,brain,4,scope)
        native=rows[-1]["choice"]
        parent.compare(game,seats,dict(native=native,defense=native),plan["qualificationSeed"],dest,True)
        pair=compare(plan,game,seats,native,plan["qualificationSeed"]+1,dest,True)
    assert pair["enrolled"]
    return dict(releaseParity=True,identicalScheduleParity=True,matchedLayout=pair["layout"],probes=pair["probes"])


def summary(rows,plan):
    all_rows=sorted(rows,key=lambda r:r["index"])
    assert [r["index"] for r in all_rows]==list(range(len(plan["origins"])))
    pairs=[r for r in all_rows if r["enrolled"]]
    scores={arm:0. for arm in ARMS}
    colors={arm:{"white":0., "black":0.} for arm in ARMS}
    coverage={arm:Counter() for arm in ARMS}
    transitions,blocks=Counter(),{}
    common_replies=Counter()
    changed=0
    forfeits=[]
    for r in all_rows:
        side=r["side"]
        delta=0.
        for arm,outcome in r.get("outcomes",{"prefix":r.get("outcome",{})}).items():
            if outcome.get("failedSide"):
                forfeits.append([r["index"],arm,outcome])
        if r["enrolled"]:
            pts={}
            for a in ARMS:
                pts[a]=previous.base.points(r["outcomes"][a],side)
                scores[a]+=pts[a]
                colors[a][("white","black")[side]]+=pts[a]
                q=r["replies"][a]
                if q is not None:
                    coverage[a]["returns"]+=1
                    coverage[a]["hits"]+=q["followup"]
            moved=r["probes"]["alternating"]["selected"]!=r["probes"]["batch"]["selected"]
            changed+=moved
            q1,q2=(r["replies"][a] for a in ARMS)
            if not moved and q1 and q2 and q1["move"]==q2["move"]:
                common_replies["pairs"]+=1
                for a in ARMS:common_replies[a]+=r["replies"][a]["followup"]
            delta=pts["alternating"]-pts["batch"]
            transitions[f"{pts['batch']:g} to {pts['alternating']:g}"]+=1
        block=blocks.setdefault(r["block"],{})
        assert side not in block
        block[side]=delta
    assert all(set(b)=={0,1} for b in blocks.values())
    strata=[[sum(v.values())/2 for k,v in blocks.items() if k%2==j] for j in (0,1)]
    rng=random.Random(plan["bootstrapSeed"])
    boot=sorted(sum(sum(rng.choices(s,k=len(s))) for s in strata)/len(blocks) for _ in range(10000))
    ci=[boot[249],boot[9749]]
    medians={}
    for a in ARMS:
        medians[a]={k:median(r["probes"][a][k] for r in pairs) if pairs else None
                    for k in ("menus","children","completedUpdates","cfrNodeVisits","valueNodeVisits")}
        medians[a]["solverWallSeconds"]=median(r["elapsed"][a] for r in pairs) if pairs else None
    return dict(scheduled=len(all_rows),enrolled=len(pairs),points=scores,colorPoints=colors,coverage=coverage,
                originCountsByColor=dict(Counter(("white","black")[r["side"]] for r in pairs)),
                identicalMoveAndReply=common_replies,changedMoves=changed,transitions=transitions,medians=medians,
                deltaPerScheduled=(scores["alternating"]-scores["batch"])/len(all_rows),paired95=ci,forfeits=forfeits,
                qualifiesForReplication=len(pairs)>=24 and ci[0]>0 and not forfeits)


if __name__=="__main__":
    path=Path(sys.argv[1]).resolve()
    plan=forks.read(path)
    out=ROOT/plan["output"]
    if len(sys.argv)==2:
        with (forks.compute_slot(plan["id"]),patch.object(batch,"__file__",__file__),
              patch.object(batch.method,"build",build.build),patch.object(batch,"summarize",summary),
              patch.object(shared.bounded,"run_logged",previous.lanes.run_logged)):
            batch.run(plan,path,out)
    else:
        previous.base.parent.configure(plan)
        stage,index=sys.argv[2],int(sys.argv[3])
        dest=out/stage/str(index)
        if stage=="qualification":
            receipt=qualify(plan,dest)
        else:
            assert stage=="forks"
            with patch.object(previous,"compare",compare):
                receipt=previous.origin(plan,index,dest)
        shared.save(dest/"receipt.json",receipt)

"""Change the refill target at one common private decision, then fork differing actions."""
from collections import Counter, defaultdict
from contextlib import ExitStack, closing
import os
from pathlib import Path
import random
import sys
import time
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.v5_deadline_reserve.player import wire
from benchmarks.v6_live_forks.controller import copy_worker
from benchmarks.v6_tactical_sampler.verify_release import check_native
from benchmarks.v8_before_commit import study as base
from benchmarks.v8_matched_width import build as builder
from benchmarks.v8_wide_deep_forks import lanes

batch, forks, live, shared = base.batch, base.forks, base.live, base.shared
WIDTHS = (32, 256)


def environment(side):
    return dict(FOGITOS_TARGET_256="1", FOGITOS_ADD_128="0", FOGITOS_EXACT_BELIEF="1",
                FOGITOS_FRESH_GROWTH="joint", FOGITOS_FRESH_DEPTH_AUDIT="1",
                FOGITOS_WIDE_WHITE_SIGHTING=str(int(side == 0)))


def seats_for(p, spec, scope, rounds=0):
    seats = []
    for side, name in enumerate(("white", "black")):
        focal = side == spec["side"]
        folder = ROOT/p["output"]/name if focal else ROOT/p["baseLaboratory"]
        cfg = SimpleNamespace(brain=str(folder/"brain"), engine=str(ROOT/p["stockfish"]), role="candidate",
                              seed=spec["seed"] + 1000000*side, rounds=rounds, laboratory=True, metrics=None)
        with patch.dict(os.environ, environment(side) if focal else {}):
            seat = live.Seat(live.CONTROL, cfg, name[0])
        scope.callback(seat.close)
        seats.append(seat)
    return seats


def probe(game, seat, width, seed):
    side = game.seat
    seq, previous = seat.context
    views = [*game.pending[side], live.referee.observation(game.board, side == 0)]
    worker, receipt = copy_worker(seat.workers[0])
    with closing(worker):
        assert forks.lab(worker, f"LABWIDTH {width} {seed}") == {"armed":True}
        end = time.monotonic() + 900
        worker.send(wire(seq+1, previous, "-", game.clocks[side], end, views))
        row = worker.read(end)
        if row is None or row["seq"] != seq+1:
            raise RuntimeError("width probe watchdog or mismatched sequence")
    if row["choice"] != "-":
        assert row["combinedBelief"] and row["tacticalEnabled"] and not row["samplerExpired"]
        assert row["rootTarget"] == width and row["extraRootBudget"] == 0
        assert row["labMain"] == 54 and row["iterations"] == 64
        assert row["choice"] in {m.uci() for m in live.referee.fow_moves(game.board)}
    elif not row["empty"]:
        raise RuntimeError("incomplete fixed-work search")
    return row, receipt["signature"]


def paired(game, seat, seed, repeat=False):
    order = list(WIDTHS)
    random.Random(seed+1).shuffle(order)
    rows, signatures = {}, []
    for width in order + ([order[0]] if repeat else []):
        row, signature = probe(game, seat, width, seed)
        signatures.append(signature)
        if width in rows:
            for key in ("choice","strategy","positions","labCarry","rootWorlds","iterations","expansions"):
                assert rows[width][key] == row[key], key
        rows[width] = row
    assert len(set(signatures)) == 1
    for key in ("empty","positions","labCarry","carriedWorlds","distinctCarried","offPathWorlds"):
        assert rows[32].get(key) == rows[256].get(key), key
    assert rows[32]["empty"] == (rows[256]["choice"] == "-")
    return rows, signatures[0]


def qualify(p, dest):
    case = base.parent.example(p)
    for name, folder in (("release",p["frozenExperiment"]),("forkable",p["baseLaboratory"])):
        with ExitStack() as scope:
            _, _, rows = forks.replay_private_prefix(p,case,ROOT/folder/"brain",4,scope)
        if name == "release":
            reference = rows
        else:
            assert reference == rows
    checked = {}
    for side, name in enumerate(("white", "black")):
        check_native(name, [(ROOT/file, ROOT/p["stockfish"], environment(side))
                            for file in (p["archivedWorkers"][name], p["output"]+"/"+name+"/brain")])
        game = live.Game()
        with ExitStack() as scope:
            seats = seats_for(p,dict(side=side,seed=p["qualificationSeed"]),scope,rounds=4)
            for ply in range(8 + side):
                move = case["prefix"][ply+1]["move"]
                assert seats[game.seat].gen.send("prefix "+move) is None
                row, early = live.decide(game,seats)
                assert not early and row["move"] == move and not live.commit(game,row)
            votes, signature = paired(game,seats[side],p["qualificationSeed"]+side,True)
            checked[name] = {w:r["rootWorlds"] for w,r in votes.items()}
            shared.save(dest/(name+".json"),dict(votes=votes,signature=signature))
    assert any(x[256] > x[32] for x in checked.values()), checked
    return dict(frozenParity=True, rc4Parity=True, sameWidthRepeat=True, roots=checked)


def origin(p, index, dest):
    spec = p["origins"][index]
    side, seed = spec["side"], spec["seed"]+116
    result = dict(index=index, block=spec["block"], side=side, turn=spec["turn"], enrolled=False)
    game = live.Game()
    with ExitStack() as scope:
        seats = seats_for(p,spec,scope)
        for ply in range(2*(spec["turn"]-1)+side):
            outcome = live.end(game)
            if not outcome:
                if ply < len(spec["opening"]):
                    assert seats[game.seat].gen.send("prefix "+spec["opening"][ply]) is None
                row,outcome = live.decide(game,seats)
                if not outcome:
                    if ply < len(spec["opening"]):
                        assert row["move"] == spec["opening"][ply]
                    outcome = live.commit(game,row)
            if outcome:
                live.log_game(dest,"prefix",game,outcome)
                return result | dict(reason="terminal before origin",outcome=outcome)
        outcome = live.end(game)
        live.log_game(dest,"prefix",game,outcome or dict(result="*",reason="width origin"))
        if outcome:
            return result | dict(reason="terminal at origin",outcome=outcome)
        if any(s.context is None for s in seats):
            return result | dict(reason="busy at origin")
        votes, signature = paired(game,seats[side],seed)
        shared.save(dest/"probes.json",dict(signature=signature,votes=votes))
        if votes[32]["empty"]:
            return result | dict(reason="empty belief")
        row, outcome = live.decide(game,seats)
        if outcome:
            return result | dict(reason="common turn forfeit",outcome=outcome)
        if row["decisionSource"] != "search" or any(s.context is None for s in seats):
            return result | dict(reason="common timed actor unavailable")
        shared.save(dest/"ordinary.json",row)
        moves = {str(w):r["choice"] for w,r in votes.items()}
        result.update(enrolled=True, moves=moves, changed=moves["32"]!=moves["256"],
                      roots=[votes[w]["rootWorlds"] for w in WIDTHS], positions=votes[32]["positions"])
        if not result["changed"]:
            return result
        clocks = list(game.clocks)
        clocks[side] += 2
        order = list(moves)
        random.Random(seed+2).shuffle(order)
        tails = {arm:forks.continuation(game,seats,dict(postDecisionClocks=clocks),moves[arm],seed+3,dest,arm,False)
                 for arm in order}
        a,b = tails.values()
        assert a["probes"] == b["probes"] and a["postDecisionClocks"] == b["postDecisionClocks"]
        assert base.signature(a["snapshot"]) == base.signature(b["snapshot"])
        shared.save(dest/"tails.json",tails)
        return result | dict(outcomes={arm:r["outcome"] for arm,r in tails.items()})


def summarize(rows,p):
    groups, transitions, exclusions, forfeits = defaultdict(list), Counter(), Counter(), []
    sides = {i:dict(pairs=0,narrow=0.,wide=0.) for i in (0,1)}
    for r in rows:
        delta = 0.
        for key, outcome in r.get("outcomes",{"prefix":r.get("outcome",{})}).items():
            if outcome.get("failedSide"):
                forfeits.append([r["index"],key,outcome])
        if not r["enrolled"]:
            exclusions[r["reason"]] += 1
        elif r["changed"]:
            a,b = [base.points(r["outcomes"][str(w)],r["side"]) for w in WIDTHS]
            delta = b-a
            transitions[f"{a:g} to {b:g}"] += 1
            s = sides[r["side"]]
            s["pairs"]+=1
            s["narrow"]+=a
            s["wide"]+=b
        groups[r["block"]].append(delta)
    assert all(len(xs)==2 for xs in groups.values())
    blocks = [[sum(xs)/2 for block,xs in groups.items() if block%2 == stratum] for stratum in (0,1)]
    rng = random.Random(p["bootstrapSeed"])
    draws = sorted(sum(sum(rng.choices(xs,k=len(xs))) for xs in blocks)/len(groups) for _ in range(10000))
    interval = [draws[249],draws[9749]]
    enrolled = sum(r["enrolled"] for r in rows)
    changed = sum(transitions.values())
    qualified = enrolled>=48 and changed>=12 and not forfeits
    direction = ("wider" if interval[0]>0 else "narrower" if interval[1]<0 else None) if qualified else None
    return dict(scheduled=len(rows),enrolled=enrolled,changed=changed,bySide=sides,transitions=transitions,
                exclusions=exclusions,forfeits=forfeits,deltaPerScheduled=sum(map(sum,groups.values()))/len(rows),
                openingPaired95=interval,direction=direction,
                actualWidthIncrease=sum(r["roots"][1]>r["roots"][0] for r in rows if r["enrolled"]))


if __name__ == "__main__":
    path = Path(sys.argv[1]).resolve()
    plan = forks.read(path)
    out = ROOT/plan["output"]
    if len(sys.argv)==2:
        with forks.compute_slot(plan["id"]), patch.object(batch.method,"build",builder.build), \
             patch.object(batch,"__file__",__file__), patch.object(batch,"summarize",summarize), \
             patch.object(shared.bounded,"run_logged",lanes.run_logged):
            batch.run(plan,path,out)
    else:
        base.parent.configure(plan)
        stage,index=sys.argv[2],int(sys.argv[3])
        dest=out/stage/str(index)
        shared.save(dest/"receipt.json",qualify(plan,dest) if stage=="qualification" else origin(plan,index,dest))

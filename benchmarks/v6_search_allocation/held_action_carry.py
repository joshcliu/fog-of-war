"""Intervene on search while holding the played move, reply and clocks fixed."""

import copy
import argparse
from contextlib import ExitStack
import hashlib
import json
from pathlib import Path
import shutil
import time
from types import SimpleNamespace
from unittest.mock import patch

from benchmarks.compute_slot import compute_slot
from benchmarks.v6_search_allocation import game_forks as forks
from benchmarks.v6_search_allocation import local_clone_cleanup as cleanup
from benchmarks.v6_live_forks.controller import ChildWorker

ROOT = Path(__file__).resolve().parents[2]
PLAN = ROOT / "benchmarks/plans/local-v6-held-action-carry-2026-11-20-v1.json"
live = forks.live
KEYS = ("move", "strategy", "carriedWorlds", "rootWorlds", "iterations", "expansions", "positions", "decisionSource")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def put(path, data):
    with path.open("x") as stream:
        json.dump(data, stream, indent=2)
        stream.write("\n")


def decision(row):
    return {key: row.get(key) for key in KEYS}


def standardize(game, side, bank, elapsed, charge):
    if not 0 <= elapsed <= charge < bank:
        raise RuntimeError(f"Cannot standardize {elapsed:.3f}s to {charge}s at bank {bank:.3f}s")
    game.clocks[side] = bank - charge


def exercise(plan, origin, seats, staged, mode, ordinary, future):
    park, seq, prefix_time, _ = staged
    game = copy.deepcopy(origin)
    side = game.seat
    seat = seats[side]
    margin = plan["standardDebitSeconds"]
    calibrated = plan.get("debitMethod") == "measured common prefix and ordinary reply"
    charge = prefix_time + margin if calibrated else margin
    with forks.branch(seat.workers[0], park["state"]) as worker, ExitStack() as scope:
        opponent, _ = seats[1-side].snapshot()
        scope.callback(opponent.close)
        standby, _ = forks.copy_worker(seat.workers[1])
        scope.callback(standby.close)
        worker.send(f"RUN {mode}\n".encode())
        assert forks.recv(worker) == {"resumed": True}
        start = time.monotonic()
        answer = forks.recv(worker)
        elapsed = prefix_time + time.monotonic() - start
        assert answer["seq"] == seq and answer["choice"] in answer["strategy"]
        actual = answer["choice"] if ordinary is None else ordinary["committed"]
        standardize(game, side, game.clocks[side], elapsed, charge)
        actor = live.Seat(live.CONTROL, seat.args, seat.side,
                          [forks.Borrowed(worker), forks.Borrowed(standby)], (seq, actual))
        scope.callback(actor.close)
        actors = [actor, opponent] if side == 0 else [opponent, actor]
        for i, a in enumerate(actors):
            for j, w in enumerate(a.workers):
                seed = future + 2*i + j
                assert forks.moves.lab(w, f"LABSTREAM {seed}")["seed"] == seed
        record = dict(proposed=answer["choice"], committed=actual, firstPolicy=answer["strategy"],
                      completed=answer["targetCompleted"], firstElapsed=elapsed,
                      prefixElapsed=prefix_time, firstDebit=charge)
        assert live.commit(game, answer, actual) is None
        record["terminal"] = live.end(game)
        if not record["terminal"]:
            reply_bank = game.clocks[1-side]
            row, failure = live.decide(game, actors)
            assert failure is None
            spent = reply_bank - game.clocks[1-side]
            reply_debit = margin
            if calibrated:
                reply_debit = spent + margin if ordinary is None else ordinary["replyDebit"]
            standardize(game, 1-side, reply_bank, spent, reply_debit)
            record.update(reply=decision(row), replyElapsed=spent, replyDebit=reply_debit)
            assert live.commit(game, row) is None
            record["terminal"] = live.end(game)
        if not record["terminal"]:
            record["nextClocks"] = game.clocks.copy()
            row, failure = live.decide(game, actors)
            assert failure is None
            record["next"] = decision(row)
        # Verify the exact wire inputs of both players after the next search.
        record["wireSha256"] = [hashlib.sha256(json.dumps(w).encode()).hexdigest() for w in game.wire_input]
        return record


def family(plan, index, ply):
    seed = plan["seedStart"] + index
    with ExitStack() as scope:
        seats = []
        for i in (0, 1):
            args = SimpleNamespace(brain=str(ROOT/plan["brain"]), role="candidate",
                                   engine=str(ROOT/plan["engine"]), rounds=plan["rounds"],
                                   seed=seed+1000000*i, laboratory=False, metrics=None)
            seat = live.Seat(live.CONTROL, args, ("w", "b")[i])
            scope.callback(seat.close)
            seats.append(seat)
        origin = live.Game()
        early = live.play(origin, seats, ply)
        data = dict(seed=seed, ply=ply, prefix=[r["move"] for r in origin.trace], originClocks=origin.clocks.copy())
        if early or any(s.context is None for s in seats):
            return dict(data, status="unenrolled", early=early, reason="prefix ended or supervisor busy")
        staged, missing = forks.stage_turn(origin, seats)
        if missing:
            return dict(data, status="unenrolled", reason=missing)
        arms = {}
        for name, mode in (("ordinary", "native"), ("repeat", "native"), ("target", "challenger")):
            arms[name] = exercise(plan, origin, seats, staged, mode, arms.get("ordinary"),
                                  plan["futureSeedStart"]+8*index)
        parent = seats[origin.seat].workers[0]
        parent.send(b"RUN native\n")
        assert forks.recv(parent) == {"resumed": True} and forks.recv(parent)["seq"] == staged[1]
        original, repeat, target = arms.values()
        data.update(arms=arms, boundary=staged[0]["state"])
        for name, arm in arms.items():
            keys = ["committed", "wireSha256", "reply", "terminal", "nextClocks"]
            if name == "repeat":
                keys += ["firstPolicy", "proposed", "next"]
            for key in keys:
                if original.get(key) != arm.get(key):
                    return dict(data, status="integrity failure", arm=name, mismatch=key)
        if original["terminal"]:
            return dict(data, status="terminal before next decision")
        a, b = original["next"], target["next"]
        pa, pb = a["strategy"] or {}, b["strategy"] or {}
        if not pa or not pb:
            return dict(data, status="no next published policy", changed=a["move"] != b["move"])
        tv = sum(abs(pa.get(k,0)-pb.get(k,0)) for k in pa.keys() | pb.keys())/2
        return dict(data, status="eligible", changed=a["move"] != b["move"], policyTV=tv)


def main(path):
    plan = json.loads(path.read_bytes())
    assert digest(ROOT/plan["brain"]) == plan["brainSha256"] and digest(ROOT/plan["engine"]) == plan["engineSha256"]
    with compute_slot("Fixed-move retained-search comparison"), patch.object(ChildWorker, "close", cleanup.close):
        dest = ROOT/plan["output"]
        dest.mkdir(exist_ok=False)
        shutil.copyfile(path, dest/"protocol.json")
        shutil.copyfile(__file__, dest/"runner.py")
        results = []
        for index, ply in enumerate(plan["forkPlies"]):
            try:
                row = family(plan, index, ply)
            except Exception as exc:
                put(dest/"failure.json", dict(index=index, error=repr(exc)))
                raise
            put(dest/f"case-{index:02d}.json", row)
            results.append(row)
            if row["status"] == "integrity failure":
                raise RuntimeError((index, row["mismatch"], row["arm"]))
        eligible = [r for r in results if r["status"] == "eligible"]
        summary = dict(assigned=len(results), eligible=len(eligible), armsWithChangedNextMove=sum(r["changed"] for r in eligible),
                       changedNextPolicy=sum(r["policyTV"]>0 for r in eligible),
                       activated=sum(r["arms"]["target"]["completed"]>0 for r in eligible),
                       changedNaturalFirst=sum(r["arms"]["target"]["proposed"] != r["arms"]["ordinary"]["proposed"] for r in eligible),
                       runnerSha256=digest(Path(__file__)), protocolSha256=digest(path))
        put(dest/"summary.json", summary)
        print(json.dumps(summary))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path, nargs="?", default=PLAN)
    main(parser.parse_args().plan)

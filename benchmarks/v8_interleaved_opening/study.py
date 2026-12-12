"""Three terminal continuations of one private opening decision."""
from collections import Counter
from contextlib import ExitStack
from copy import deepcopy
from pathlib import Path
from statistics import median
from unittest.mock import patch
import random
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.v8_wide_deep_forks import study as previous
from benchmarks.v8_interleaved_opening import build

batch, forks, live, shared = previous.batch, previous.forks, previous.live, previous.shared
ARMS = ("wide", "deep", "alternating")


def fork_arm(seats, side, native, arm, seed, scope):
    copies, signatures = [], []
    for i, original in enumerate(seats):
        seq, actual = original.context
        workers, ids = [], []
        for worker in original.workers:
            child, receipt = previous.copy_worker(worker)
            scope.callback(child.close)
            workers.append(child)
            ids.append(receipt["signature"])
        signatures.append([seq, actual, ids])
        if i == side:
            assert actual == native
            start = time.monotonic()
            probe = forks.lab(workers[0], f"LABWIDTHDEPTH {arm} {native} {seed}")
            seconds = time.monotonic() - start
            assert probe["native"] == native
            actual = probe["selected"]
        seat = previous.Seat(original.function, original.args, original.side, workers, (seq, actual))
        scope.callback(seat.close)
        copies.append(seat)
    return copies, signatures, probe, seconds


def play_arm(game, seats, side, move, clocks, dest, arm, fixed):
    g = deepcopy(game)
    g.clocks = clocks.copy()
    ply = len(g.trace)
    if clocks[side] <= 0:
        g.clocks[side] = 0.
        outcome = g.forfeit("Time forfeit")
    else:
        assert live.commit(g, {"move": move}) is None
        assert g.frames[-1]["clocks"] == [round(c + (2 if i == side else 0), 6)
                                          for i, c in enumerate(clocks)]
        outcome = live.play(g, seats, ply + 3)
        if len(g.trace) == ply + 3 and not (outcome and outcome.get("failedSide")):
            checked = seats[side].workers if seats[side].context is not None else seats[side].workers[1:]
            assert all(forks.lab(worker, "LABACTUAL") == {"actual": move} for worker in checked)
        if outcome is None:
            outcome = live.play(g, seats, ply + 5 if fixed else 800)
    if outcome is None:
        assert fixed
        outcome = dict(result="*", reason="fixed work")
    reply = None
    if len(g.trace) > ply + 2:
        turn = g.trace[ply + 2]
        assert turn["ply"] == ply + 2 and turn["side"] == ("white", "black")[side]
        actual = g.trace[ply + 1]["move"]
        seen = set(turn.get("priorReplyMoves", "").split()) if turn["decisionSource"] == "search" else set()
        deep = set(turn.get("priorDeepReplyMoves", "").split()) if turn["decisionSource"] == "search" else set()
        assert deep <= seen
        reply = dict(move=actual, seen=actual in seen, followup=actual in deep)
    live.log_game(dest, arm, g, outcome)
    if not fixed:
        forks.audit_frames(dict(frames=g.frames, **outcome), 800)
    return outcome, reply


def compare(plan, game, seats, native, seed, dest, fixed=False):
    side = game.seat
    order = list(ARMS)
    random.Random(seed).shuffle(order)
    probes, elapsed, copies, streams, signatures = {}, {}, {}, {}, {}
    outcomes, replies = {}, {}
    with ExitStack() as scope:
        for arm in order:
            copies[arm], signatures[arm], probes[arm], elapsed[arm] = fork_arm(
                seats, side, native, arm, seed, scope)
        for arm in ARMS:
            streams[arm] = batch.streams(copies[arm], seed + 100)
            assert signatures[arm] == signatures["wide"] and streams[arm] == streams["wide"]
        charge = max(plan["seconds"], *elapsed.values())
        clocks = game.clocks.copy()
        clocks[side] -= charge
        shared.save(dest / "fork.json", dict(probeOrder=order, before=game.clocks, afterCharge=clocks,
                    sourceSignatures=signatures["wide"], streams=streams, probes=probes, elapsed=elapsed, charge=charge))
        random.Random(seed + 1).shuffle(order)
        for arm in order:
            outcomes[arm], replies[arm] = play_arm(game, copies[arm], side, probes[arm]["selected"],
                                                    clocks, dest, arm, fixed)
            for seat in copies[arm]:
                seat.close()
    return dict(enrolled=True, probes=probes, charge=charge, elapsed=elapsed, outcomes=outcomes, replies=replies)


def qualify(plan, dest):
    base = previous.base.parent
    case = base.example(plan)
    def replay(brain):
        with ExitStack() as scope:
            return forks.replay_private_prefix(plan, case, brain, 4, scope)[2]
    expected = replay(ROOT / plan["frozenExperiment"] / "brain")
    assert expected == replay(ROOT / plan["baseLaboratory"] / "brain")
    brain = ROOT / plan["output"] / "brain"
    assert expected == replay(brain)
    with ExitStack() as scope:
        game, seats, rows = forks.replay_private_prefix(plan, case, brain, 4, scope)
        native = rows[-1]["choice"]
        base.compare(game, seats, dict(native=native, defense=native), plan["qualificationSeed"], dest, True)
        result = compare(plan, game, seats, native, plan["qualificationSeed"] + 1, dest, fixed=True)
    probes = result["probes"]
    assert all(p["rootPaths"] == probes["wide"]["rootPaths"] > 0 and p["completedUpdates"] > 0
               for p in probes.values())
    assert probes["wide"]["followupMenus"] == 0 and probes["deep"]["followupMenus"] > 0
    a = probes["alternating"]
    assert a["compared"] >= 2 and 0 < a["integratedFollowups"] <= a["followupMenus"]
    assert a["stableStreak"] <= 2 and (a["stop"] != "stable" or a["stableStreak"] == 2)
    return dict(releaseParity=True, identicalMoveControl=True, probes=probes)


def summary(rows, plan):
    rows = sorted(rows, key=lambda row: row["index"])
    assert len(rows) == len(plan["origins"])
    pairs = [r for r in rows if r["enrolled"]]
    points = {arm: {r["index"]: previous.base.points(r["outcomes"][arm], r["side"]) for r in pairs}
              for arm in ARMS}
    forfeits = [(r["index"], arm, o) for r in rows
                for arm, o in r.get("outcomes", {"prefix": r.get("outcome", {})}).items() if o.get("failedSide")]
    stats = {}
    for arm in ARMS:
        returns = [r["replies"][arm] for r in pairs if r["replies"][arm] is not None]
        p = [r["probes"][arm] for r in pairs]
        stats[arm] = dict(points=sum(points[arm].values()), returns=len(returns),
                          covered=sum(o["followup"] for o in returns),
                          medianUpdates=median(v["completedUpdates"] for v in p) if p else None,
                          medianFollowups=median(v["followupMenus"] for v in p) if p else None,
                          colorPoints={s:sum(points[arm][r["index"]] for r in pairs if r["side"] == i)
                                       for i, s in enumerate(("white","black"))})
    comparisons = {}
    for ref in ("wide", "deep"):
        blocks, transitions = {}, Counter()
        both_returns = covered = control = changed = 0
        for r in rows:
            delta = 0.
            if r["enrolled"]:
                a, b = points["alternating"][r["index"]], points[ref][r["index"]]
                delta = a - b
                transitions[f"{b:g} to {a:g}"] += 1
                changed += r["probes"]["alternating"]["selected"] != r["probes"][ref]["selected"]
                ra, rb = r["replies"]["alternating"], r["replies"][ref]
                if ra is not None and rb is not None:
                    both_returns += 1
                    covered += ra["followup"]
                    control += rb["followup"]
            block = blocks.setdefault(r["block"], {})
            assert r["side"] not in block
            block[r["side"]] = delta
        assert all(set(b) == {0,1} for b in blocks.values())
        strata = [[sum(v.values())/2 for k,v in blocks.items() if k%2 == parity] for parity in (0,1)]
        rng = random.Random(plan["bootstrapSeed"])
        boot = sorted(sum(sum(rng.choices(s, k=len(s))) for s in strata)/len(blocks) for _ in range(10000))
        comparisons[ref] = dict(deltaPerScheduled=(stats["alternating"]["points"]-stats[ref]["points"])/len(rows),
                                paired95=[boot[249],boot[9749]], changes=changed, transitions=dict(transitions),
                                jointReturns=both_returns, alternatingHits=covered, controlHits=control)
    a = stats["alternating"]
    deep = comparisons["deep"]
    active = sum(r["probes"]["alternating"]["integratedFollowups"] > 0 for r in pairs)
    stable = sum(r["probes"]["alternating"]["stop"] == "stable" for r in pairs)
    checks = dict(enrollment=len(pairs)>=24, integrated=bool(pairs) and active>=.75*len(pairs),
                  coverage=deep["jointReturns"]>=24 and deep["alternatingHits"]>=.9*deep["jointReturns"]
                           and deep["alternatingHits"]>=deep["controlHits"]-1,
                  updates=bool(pairs) and a["medianUpdates"]>stats["deep"]["medianUpdates"],
                  points=comparisons["wide"]["paired95"][0]>0 and a["points"]>=stats["deep"]["points"],
                  clean=not forfeits)
    return dict(scheduled=len(rows), enrolled=len(pairs), stats=stats, comparisons=comparisons, forfeits=forfeits,
                integratedCases=active, stoppedStable=stable, checks=checks, qualifies=all(checks.values()))


if __name__ == "__main__":
    path = Path(sys.argv[1]).resolve()
    plan = forks.read(path)
    out = ROOT / plan["output"]
    if len(sys.argv) == 2:
        with (forks.compute_slot(plan["id"]), patch.object(batch, "__file__", __file__),
              patch.object(batch.method, "build", build.build), patch.object(batch, "summarize", summary),
              patch.object(shared.bounded, "run_logged", previous.lanes.run_logged)):
            batch.run(plan, path, out)
    else:
        previous.base.parent.configure(plan)
        stage, index = sys.argv[2], int(sys.argv[3])
        dest = out / stage / str(index)
        if stage == "qualification":
            receipt = qualify(plan, dest)
        else:
            assert stage == "forks"
            with patch.object(previous, "compare", compare):
                receipt = previous.origin(plan, index, dest)
        shared.save(dest / "receipt.json", receipt)

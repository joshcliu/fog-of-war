"""Spend one fixed grant on a committed move before or after the opponent reply is observed."""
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
from benchmarks.v8_matched_solver_order import study as prior
from benchmarks.v8_reveal_timing import build

previous, batch, forks, shared = prior.previous, prior.batch, prior.forks, prior.shared
live = previous.live
ARMS = ("before", "after")


def clone(seat, scope, actual=None):
    copy, receipt = seat.snapshot(actual)
    scope.callback(copy.close)
    return copy, receipt


def probe(actor, native, seed, views=("-", "-")):
    start = time.monotonic()
    cmd = " ".join(("LABREVEAL", str(seed), native, *views))
    receipt = prior.read_finished(actor.workers[0], cmd)
    assert receipt["committed"] == native and receipt["blind"] == (views == ("-", "-"))
    assert receipt["menus"] == sum(receipt["privateMenus"].values()) + receipt["prerequisites"]
    assert receipt["completedUpdates"] == (64 if receipt["menus"] == 128 else 0)
    if receipt["menus"] == 128:
        assert receipt["cfrNodeVisits"] > 0 and receipt["valueNodeVisits"] > 0
    if views != ("-", "-"):
        assert set(receipt["privateMenus"]) <= {"".join(views)}
    return receipt, time.monotonic() - start


def compare(plan, game, seats, native, seed, dest, fixed=False):
    side = game.seat
    probes, elapsed, focal, opponent, outcomes, returns = {}, {}, {}, {}, {}, {}
    row_path = dest / "decision.json"
    own_row = forks.read(row_path) if row_path.exists() else {"move": native}
    assert own_row["move"] == native
    with ExitStack() as scope:
        focal["before"], start_receipt = clone(seats[side], scope, native)
        focal["after"], receipt = clone(seats[side], scope, native)
        assert start_receipt == receipt
        # The opponent has not yet received a request. The blind worker gets only the locked own move.
        probes["before"], elapsed["before"] = probe(focal["before"], native, seed)
        if fixed:
            twin, receipt = clone(seats[side], scope, native)
            assert receipt == start_receipt and probe(twin, native, seed)[0] == probes["before"]
            twin.close()
        common = deepcopy(game)
        assert live.commit(common, own_row) is None
        outcome = live.end(common)
        if not outcome:
            reply, outcome = live.decide(common, seats)
        if not outcome:
            outcome = live.commit(common, reply) or live.end(common)
        if outcome:
            live.log_game(dest, "common", common, outcome)
            return dict(enrolled=False, reason="terminal at common reply", outcome=outcome)
        assert common.seat == side
        views = tuple([*common.pending[side], live.referee.observation(common.board, side == 0)])
        assert len(views) == 2 and all(len(v) == 64 for v in views)
        assert views == tuple(frame[("white", "black")[side]] for frame in common.frames[-2:])
        probes["after"], elapsed["after"] = probe(focal["after"], native, seed, views)
        key = "".join(views)
        used = {arm: probes[arm]["privateMenus"].get(key, 0) for arm in ARMS}
        evidence = dict(ownMove=native, sharedReply=reply["move"], privateViews=views,
                        commonClocks=common.clocks.copy(), startSignature=start_receipt, probes=probes,
                        seconds=elapsed, expansionsOnObservedHistory=used)
        shared.save(dest / "fork.json", evidence)
        if any(p["menus"] != 128 for p in probes.values()):
            return dict(enrolled=False, reason="incomplete fixed allocation", **evidence)
        if seats[1-side].context is None:
            return dict(enrolled=False, reason="busy common opponent", **evidence)
        opponent["before"], signature = clone(seats[1-side], scope)
        opponent["after"], receipt = clone(seats[1-side], scope)
        assert signature == receipt
        order = list(ARMS)
        random.Random(seed + 1).shuffle(order)
        expected_streams = None
        for arm in order:
            actors = [focal[arm], opponent[arm]] if side == 0 else [opponent[arm], focal[arm]]
            streams = batch.streams(actors, seed + 100)
            if expected_streams is None:
                expected_streams = streams
            assert streams == expected_streams
            g = deepcopy(common)
            start = len(g.trace)
            assert g.clocks == evidence["commonClocks"] and actors[side].context[1] == native
            row, outcome = live.decide(g, actors)
            assert g.wire_input[side][-3:-1] == list(views)
            if outcome:
                returns[arm] = None
            else:
                returns[arm] = {k: row.get(k) for k in ("move", "decisionSource", "carriedWorlds",
                                                       "rootWorlds", "priorReplyMoves", "priorDeepReplyMoves")}
                outcome = live.commit(g, row) or live.play(g, actors, start + 4 if fixed else 800)
            if outcome is None:
                assert fixed
                outcome = dict(result="*", reason="fixed replay")
            live.log_game(dest, arm, g, outcome)
            if not fixed:
                forks.audit_frames(dict(frames=g.frames, **outcome), 800)
            outcomes[arm] = outcome
            for actor in actors:
                actor.close()
    return dict(enrolled=True, ownMove=native, sharedReply=reply["move"], commonClocks=common.clocks,
                expansionsOnObservedHistory=used, probes=probes, seconds=elapsed, returns=returns, outcomes=outcomes)


def qualify(plan, dest):
    parent = previous.base.parent
    case = parent.example(plan)
    def replay(path):
        with ExitStack() as scope:
            return forks.replay_private_prefix(plan, case, path, 4, scope)[2]
    brain = ROOT / plan["output"] / "brain"
    expected = replay(ROOT / plan["frozenExperiment"] / "brain")
    assert expected == replay(ROOT / plan["baseLaboratory"] / "brain") == replay(brain)
    with ExitStack() as scope:
        game, seats, rows = forks.replay_private_prefix(plan, case, brain, 4, scope)
        native = rows[-1]["choice"]
        parent.compare(game, seats, dict(native=native, defense=native), plan["qualificationSeed"], dest, True)
        pair = compare(plan, game, seats, native, plan["qualificationSeed"] + 1, dest, True)
    assert pair["enrolled"] and pair["expansionsOnObservedHistory"]["after"] > 0
    return dict(releaseParity=True, blindCloneParity=True, pairedPrefix=True, work=pair["probes"])


def summarize(rows, plan):
    assert sorted(r["index"] for r in rows) == list(range(len(plan["origins"])))
    eligible = [r for r in rows if r["enrolled"]]
    points = {a: 0. for a in ARMS}
    colors = {a: Counter() for a in ARMS}
    transitions, blocks, forfeits = Counter(), {}, []
    for r in rows:
        delta = 0.
        for arm, o in r.get("outcomes", {"common": r.get("outcome", {})}).items():
            if o.get("failedSide"):
                forfeits.append([r["index"], arm, o])
        if r["enrolled"]:
            values = {a: previous.base.points(r["outcomes"][a], r["side"]) for a in ARMS}
            for a, value in values.items():
                points[a] += value
                colors[a][("white", "black")[r["side"]]] += value
            delta = values["after"] - values["before"]
            transitions[f"{values['before']:g} to {values['after']:g}"] += 1
        halves = blocks.setdefault(r["block"], {})
        assert r["side"] not in halves
        halves[r["side"]] = delta
    assert all(set(v) == {0, 1} for v in blocks.values())
    strata = [[sum(v.values())/2 for k, v in blocks.items() if k%2 == parity] for parity in (0, 1)]
    rng = random.Random(plan["bootstrapSeed"])
    samples = sorted(sum(sum(rng.choices(s, k=len(s))) for s in strata)/len(blocks) for _ in range(10000))
    ci = [samples[249], samples[9749]]
    def med(values):
        return median(values) if eligible else None
    diagnostics = {}
    for a in ARMS:
        diagnostics[a] = dict(
            medianMenusOnObservedHistory=med([r["expansionsOnObservedHistory"][a] for r in eligible]),
            originsWithTargetedMenu=sum(r["expansionsOnObservedHistory"][a] > 0 for r in eligible),
            medianSeconds=med([r["seconds"][a] for r in eligible]),
            medianNodeVisits=med([r["probes"][a]["cfrNodeVisits"]+r["probes"][a]["valueNodeVisits"] for r in eligible]),
        )
    return dict(scheduled=len(rows), enrolled=len(eligible), points=points, colorPoints=colors,
                enrolledByColor=Counter(("white","black")[r["side"]] for r in eligible),
                exclusions=Counter(r["reason"] for r in rows if not r["enrolled"]), forfeits=forfeits,
                transitions=transitions, diagnostics=diagnostics,
                changedReturnMoves=sum(all(r["returns"].values()) and r["returns"]["before"]["move"] !=
                                       r["returns"]["after"]["move"] for r in eligible),
                deltaPerScheduled=(points["after"]-points["before"])/len(rows), paired95=ci,
                qualifiesForReplication=len(eligible)>=24 and ci[0]>0 and not forfeits)


if __name__ == "__main__":
    path = Path(sys.argv[1]).resolve()
    plan = forks.read(path)
    out = ROOT / plan["output"]
    if len(sys.argv) == 2:
        with (forks.compute_slot(plan["id"]), patch.object(batch, "__file__", __file__),
              patch.object(batch.method, "build", build.build), patch.object(batch, "summarize", summarize),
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


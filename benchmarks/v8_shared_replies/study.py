"""Fresh opening forks with shared v7 replies and a matched identical-search control."""
from collections import Counter
from contextlib import ExitStack
from copy import deepcopy
from pathlib import Path
from statistics import median
from unittest.mock import patch
import shutil
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.v8_reveal_fixture import study as fixture
from benchmarks.v8_reveal_timing import study as base
from benchmarks.v8_shared_replies.coupled import ARMS, couple

live, shared, forks = base.live, base.shared, base.forks


def build(plan, out):
    src = ROOT / plan["researchBrain"]
    shutil.copy2(src, out/"brain")
    assert shared.sha(out/"brain") == plan["remoteHashes"][plan["researchBrain"]]


def compare(plan, game, seats, native, seed, dest, fixed=False):
    side = game.seat
    rowfile = dest/"decision.json"
    own = forks.read(rowfile) if rowfile.exists() else dict(move=native)
    assert own["move"] == native
    with ExitStack() as scope:
        focal, probes, elapsed = {}, {}, {}
        for arm in ARMS:
            focal[arm], sign = base.clone(seats[side], scope, native)
            if arm == "before":
                original = sign
            else:
                assert original == sign
        probes["before"], elapsed["before"] = base.probe(focal["before"], native, seed)
        if fixed:
            twin, sig = base.clone(seats[side], scope, native)
            assert original == sig and base.probe(twin, native, seed)[0] == probes["before"]
            twin.close()
        common = deepcopy(game)
        assert live.commit(common, own) is None
        outcome = live.end(common)
        if not outcome:
            reply, outcome = live.decide(common, seats)
        if not outcome:
            outcome = live.commit(common, reply) or live.end(common)
        if outcome:
            live.log_game(dest, "common", common, outcome)
            return dict(enrolled=False, reason="terminal at common reply", outcome=outcome)
        views = tuple([*common.pending[side], live.referee.observation(common.board, side == 0)])
        assert views == tuple(f[("white","black")[side]] for f in common.frames[-2:])
        probes["after"], elapsed["after"] = base.probe(focal["after"], native, seed, views)
        seen = {a: probes[a]["privateMenus"].get("".join(views), 0) for a in ARMS}
        evidence = dict(ownMove=native, sharedReply=reply["move"], privateViews=views, probes=probes,
                        commonClocks=common.clocks, seconds=elapsed, expansionsOnObservedHistory=seen)
        shared.save(dest/"fork.json", dict(evidence, startSignature=original))
        if any(r["menus"] != 128 for r in probes.values()):
            return dict(enrolled=False, reason="incomplete fixed allocation", **evidence)
        if seats[1-side].context is None:
            return dict(enrolled=False, reason="busy at common reply", **evidence)
        placebo = None
        planned_placebo = fixed or plan["origins"][int(dest.name)]["placebo"]
        if planned_placebo:
            with ExitStack() as check_scope:
                copy_a, sig_a = base.clone(focal["before"], check_scope)
                copy_b, sig_b = base.clone(focal["before"], check_scope)
                assert sig_a == sig_b
                observer, _ = base.clone(seats[1-side], check_scope)
                placebo = couple(common, dict(before=copy_a, after=copy_b), observer, seed+100,
                                 dest, placebo=True, fixed=fixed)
                if fixed:
                    assert placebo["firstDifference"] is None and len(placebo["sharedReplies"]) >= 1
        # Both field actors stay live between grant and actual play. Reinitialize
        # the mutable UCI processes symmetrically after any placebo snapshots.
        for actor in focal.values():
            with ExitStack() as check_scope:
                base.clone(actor, check_scope)
        field = couple(common, focal, seats[1-side], seed+100, dest, fixed=fixed)
        return dict(enrolled=True, **evidence, outcomes=field["outcomes"], returns=field["returns"],
                    firstDifference=field["firstDifference"], commonReplyCount=len(field["sharedReplies"]),
                    commonFocalDecisions=len(field["decisions"]),
                    placebo=(dict(firstDifference=placebo["firstDifference"], decisions=len(placebo["decisions"]),
                                  sharedReplies=len(placebo["sharedReplies"]), outcomes=placebo["outcomes"]) if placebo else None))


def summarize(rows, plan):
    result = base.summarize(rows, plan)
    pairs = [r for r in rows if r["enrolled"]]
    first = [r["firstDifference"]["turn"] for r in pairs if r["firstDifference"]]
    by_turn = Counter(first)
    controls = [r for r in pairs if r["placebo"] is not None]
    def changed(d):
        return bool(d and d["turn"] <= 3)
    result.update(
        firstChangeByOwnDecision=by_turn,
        medianDecisionOfFirstChange=median(first) if first else None,
        sameMovesToEnd=sum(not r["firstDifference"] and not any(o.get("failedSide") for o in r["outcomes"].values()) for r in pairs),
        sharedRepliesAfterFork=sum(r["commonReplyCount"] for r in pairs),
        driftControl=dict(pairedOrigins=len(controls), firstThreeTreatment=sum(changed(r["firstDifference"]) for r in controls),
                          firstThreeIdentical=sum(changed(r["placebo"]["firstDifference"]) for r in controls),
                          forfeits=[r["index"] for r in controls if any(o.get("failedSide") for o in r["placebo"]["outcomes"].values())]))
    result["qualifiesForReplication"] = (len(pairs) >= 48 and result["paired95"][0] > 0
                                        and not result["forfeits"] and not result["driftControl"]["forfeits"])
    return result


if __name__ == "__main__":
    path = Path(sys.argv[1]).resolve()
    plan = forks.read(path)
    out = ROOT / plan["output"]
    if len(sys.argv) == 2:
        with (forks.compute_slot(plan["id"]), patch.object(base.batch, "__file__", __file__),
              patch.object(base.batch.method, "build", build), patch.object(base.batch, "summarize", summarize),
              patch.object(shared.bounded, "run_logged", base.previous.lanes.run_logged)):
            base.batch.run(plan, path, out)
    else:
        base.previous.base.parent.configure(plan)
        stage, index = sys.argv[2], int(sys.argv[3])
        dest = out / stage / str(index)
        if stage == "qualification":
            with patch.object(base, "compare", compare):
                result = fixture.qualify(plan, dest)
        else:
            assert stage == "forks"
            with patch.object(base.previous, "compare", compare):
                result = base.previous.origin(plan, index, dest)
        shared.save(dest/"receipt.json", result)


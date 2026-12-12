"""Measure a private-history liveness constraint in the tournament player."""
import argparse
from collections import Counter
import math
import os
from pathlib import Path
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
if __name__ == "__main__":
    os.environ.update(OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1", CUDA_VISIBLE_DEVICES="")

from benchmarks.live_belief import matches
from benchmarks.live_belief.build import ARCHIVE, build
from benchmarks.misty_goal_roster import match as roster_match
from benchmarks.search_value_checkpoint import study as prior
from benchmarks.submission_composition.study import read

strict_audit = roster_match.closed_audit


def verify_retained(row, frame):
    assert row["error"] == "whole-turn commit deadline" and row["source"] == "search_checkpoint"
    assert all(row.get(k) is True for k in ("searchInterrupted", "completedPolicyRetained", "retainedCommitUsed"))
    assert row["currentWorlds"] > 0 and row["iterations"] > 0
    assert row["move"] == frame["move"] and frame["ply"] == row["ply"] + 1
    assert row["commits"][-1] == [row["retainedCommitStage"], row["move"]]
    assert all(g["completed"] or g["input"] == g["output"] for g in row["guards"])
    elapsed, budget = row["decisionSeconds"], row["budgetSeconds"]
    assert math.isfinite(elapsed) and math.isfinite(budget) and 0 < elapsed <= budget + .05 and budget > 0


def audited_result(replay, groups, game, specs, clock):
    events = []
    checked = []
    for rows, spec in zip(groups, specs):
        group = []
        for row in rows:
            if spec["kind"] == "bounded-misty" and row.get("error") is not None:
                verify_retained(row, replay["frames"][row["ply"] + 1])
                events.append(dict(ply=row["ply"], move=row["move"], stage=row["retainedCommitStage"],
                                   elapsed=row["decisionSeconds"], budget=row["budgetSeconds"], error=row["error"]))
                # The legacy gate handles every other check. Preserve both original traces and every deadline.
                group.append(dict(row, error=None))
            else:
                group.append(row)
        checked.append(group)
    report = strict_audit(replay, checked, game, specs, clock)
    report["retainedDeadlineEvents"] = events
    return report


def activation(rows, arm):
    counts = Counter()
    assert rows and arm in ("live", "release")
    for row in rows:
        assert ("liveBelief" in row) == (arm == "live")
        assert "learnedLeaves" not in row and "opponentSlip" not in row
        counts["decisions"] += 1
        counts["emptyBelief"] += row["currentWorlds"] == 0
        counts["emergencies"] += row["source"] == "emergency"
        counts["retainedDeadlines"] += row["error"] is not None
        if arm == "live":
            obs = row["liveBelief"]
            for key in ("Own", "Opponent"):
                delta = obs["excluded" + key]
                assert type(delta) is int and delta >= 0
                counts["excluded" + key] += delta
                assert counts["excluded" + key] == obs["cumulative" + key]
    return dict(counts)


def summarize(plan, rows):
    cells = {}
    active = 0
    for game in rows:
        if game["stage"] != "population":
            continue
        arm, opponent = game["arm"], game["opponent"]
        cell = cells.setdefault((arm, opponent), {})
        key = game["seed"], game["color"]
        assert key not in cell and game["score"] in (0, .5, 1)
        cell[key] = game["score"]
        if arm == "live":
            a = read(ROOT / plan["output"] / arm / game["id"] / "game/activation.json")
            active += a["excludedOwn"] + a["excludedOpponent"] > 0
    assert len(cells) == 5
    for scores in cells.values():
        assert len(scores) == 24 and len({k[0] for k in scores}) == 12
        assert all((s, color) in scores for s, _ in scores for color in ("white", "black"))
    points = {"/".join(k): sum(v.values()) for k, v in cells.items()}
    changes = []
    for op in ("auxiliary", "misty-opening"):
        live, release = cells["live",op], cells["release",op]
        assert live.keys() == release.keys()
        changes.append(sum(live[k] - release[k] for k in live))
    passed = (points["live/frozen"] >= 15 and active >= 4 and sum(changes) >= 0
              and all(points["live/" + op] >= 12 for op in ("auxiliary", "misty-opening")))
    return dict(eligibleForConfirmation=passed, pointsOutOf24=points, normalGamesActivated=active,
                pairedAuxiliaryDifference=changes[0], pairedOpeningDifference=changes[1])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--plan", required=True, type=Path)
    parser.add_argument("--game", type=int)
    args = parser.parse_args()
    plan = read(args.plan)
    if args.game is None:
        matches.run(plan, args.plan.resolve(), "live", ARCHIVE, build, lambda rows: summarize(plan, rows))
    else:
        with patch.object(roster_match, "closed_audit", audited_result), patch.object(prior, "activation", activation):
            prior.game(plan, args.game)

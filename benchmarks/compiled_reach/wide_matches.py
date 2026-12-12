"""Same-clock paired games against the exact submission archive."""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
from statistics import median
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
if __name__ == "__main__":
    os.environ.update(OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1", CUDA_VISIBLE_DEVICES="")

from benchmarks.compiled_reach.wide_linux import ARCHIVE, build
from benchmarks.live_belief import matches, study as live
from benchmarks.misty_goal_roster import match as roster
from benchmarks.search_value_checkpoint import study as prior
from benchmarks.search_value_checkpoint.review import interval
from benchmarks.submission_composition.study import read


def audit(replay, groups, game, specs, clock):
    # The original roster audit hard-codes 32 on both sides. Apply the real
    # per-player limits, keeping the referee, private protocol and clock audits.
    assert not game["failure"] and not replay.get("failedSide")
    assert game["result"] == replay["result"] in ("1-0", "0-1", "1/2-1/2")
    assert game["reason"] == replay["reason"] and game["plies"] == len(replay["frames"])-1
    side = game["color"]
    opposite = "black" if side == "white" else "white"
    score = .5 if replay["result"] == "1/2-1/2" else float((replay["result"] == "1-0") == (side == "white"))
    assert score == game["score"]
    roster.replay_truth(replay, clock)
    sides = [side, opposite]
    report = roster.audit_game(replay, dict(zip(sides, groups)), dict(zip(sides, specs)), clock)
    for rows, spec, cap in zip(groups, specs, (128, 32)):
        assert rows and spec["kind"] == "bounded-misty" and "--catastrophe-shortcircuit" in spec["flags"]
        for row in rows:
            roots = row["roots"]
            assert row["catastropheShortcircuit"]["enabled"] and row["error"] is None
            assert len(set(roots)) == len(roots) <= min(cap, row["currentWorlds"])
            assert row["currentWorlds"] <= 262144 and row["treeNodes"] <= 8192
            assert row["uci"]["hardKills"] == row["uci"]["restarts"] == 0
            assert all(g["completed"] or g["input"] == g["output"] for g in row["guards"])
    return report


def activation(rows, arm):
    counts = Counter(live.activation(rows, "release"))
    for row in rows:
        assert ("wideRefinement" in row) == (arm == "wide")
        if arm == "wide":
            info = row["wideRefinement"]
            assert info["requested"] == 128
            if info["frozenNodes"] is not None:
                assert 8192 - 256 < info["frozenNodes"] <= 8192
                counts["frozen"] += 1
            counts["fullRoots"] += int(len(row["roots"]) == 128)
            counts["fullAt608"] += int(len(row["roots"]) == 128 and row["iterations"] >= 608)
    return dict(counts)


def summarize(plan, games):
    population = [g for g in games if g["stage"] == "population"]
    assert len(population) == 24
    by_seed = {}
    turns = []
    games_active = 0
    for g in population:
        pair = by_seed.setdefault(g["seed"], {})
        assert g["color"] not in pair and g["score"] in (0, .5, 1)
        pair[g["color"]] = g["score"]
        rows = prior.metrics(ROOT/plan["output"]/"wide"/g["id"]/"game/candidate.jsonl")
        games_active += any(len(r["roots"]) == 128 and r["iterations"] >= 608 for r in rows)
        turns.extend(rows)
    assert len(by_seed) == 12 and all(set(pair) == {"black","white"} for pair in by_seed.values())
    full = [r for r in turns if len(r["roots"]) == 128]
    eligible = [r for r in turns if r["currentWorlds"] >= 128]
    searched = [r for r in turns if r["source"] in ("search", "search_checkpoint")]
    points = sum(g["score"] for g in population)
    def work(rows):
        return dict(decisions=len(rows), atLeast608=sum(r["iterations"] >= 608 for r in rows),
                    medianIterations=median(r["iterations"] for r in rows) if rows else None)
    return dict(points=points, wins=sum(g["score"] == 1 for g in population),
                draws=sum(g["score"] == .5 for g in population), losses=sum(g["score"] == 0 for g in population),
                pairedScore=interval({s:sum(p.values())/2 for s,p in by_seed.items()}), 
                allTurns=work(turns), searched=work(searched), fullRoots=work(full),
                worldsAvailable128=len(eligible), bothTargetsGames=games_active,
                emptyBelief=sum(r["currentWorlds"] == 0 for r in turns), 
                emergencies=sum(r["source"] == "emergency" for r in turns),
                lateFullRoots=work([r for r in full if r["ply"] >= 60]),
                eligibleForConfirmation=points >= 15 and games_active >= 4)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--game", type=int)
    args = parser.parse_args()
    plan = read(args.plan)
    if args.game is None:
        matches.run(plan, args.plan.resolve(), "wide", ARCHIVE, build, lambda rows: summarize(plan, rows))
    else:
        with patch.object(live, "strict_audit", audit), patch.object(roster, "closed_audit", live.audited_result), patch.object(prior, "activation", activation):
            prior.game(plan, args.game)

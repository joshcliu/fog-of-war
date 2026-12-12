"""Screen the sealed king posterior against v5 and two independent historical opponents."""
import argparse
from collections import Counter, defaultdict
import os
from pathlib import Path
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
if __name__ == "__main__":
    os.environ.update(OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1", CUDA_VISIBLE_DEVICES="")

from benchmarks.king_posterior.build import ARCHIVE, build
from benchmarks.live_belief import matches
from benchmarks.live_belief.study import activation as original, audited_result
from benchmarks.misty_goal_roster import match as roster_match
from benchmarks.search_value_checkpoint import study as prior
from benchmarks.submission_composition.study import read


def activation(rows,arm):
    counters = Counter(original(rows,"release"))
    for row in rows:
        assert ("kingPosterior" in row) == (arm=="posterior")
        if arm=="posterior":
            stats = row["kingPosterior"]
            assert set(stats)=={"solves","ambiguous","weightedPasses","missingTracker"}
            assert type(stats["missingTracker"]) is bool
            assert all(type(stats[k]) is int and stats[k]>=0 for k in ("solves","ambiguous","weightedPasses"))
            assert stats["ambiguous"]<=stats["solves"] and (not stats["weightedPasses"] or stats["ambiguous"])
            counters.update(stats)
            counters["weightedDecisions"] += int(stats["weightedPasses"]>0)
    return dict(counters)


def summarize(plan, rows):
    points = defaultdict(dict)
    active = 0
    for game in rows:
        if game["stage"] != "population":
            continue
        arm, op = game["arm"],game["opponent"]
        pair = (game["seed"],game["color"])
        cell = points[f"{arm}/{op}"]
        assert pair not in cell and game["score"] in (0,.5,1)
        cell[pair] = game["score"]
        if arm=="posterior":
            path = ROOT/plan["output"]/arm/game["id"]/"game/activation.json"
            active += int(read(path)["weightedDecisions"]>0)
    assert len(points)==5 and all(len(rows)==24 and all((s,c) in rows for s,_ in rows for c in ("white","black")) for rows in points.values())
    totals = {key:sum(cell.values()) for key,cell in points.items()}
    ops = ("auxiliary","misty-opening")
    assert all(points[f"release/{op}"].keys()==points[f"posterior/{op}"].keys() for op in ops)
    passed = (totals["posterior/frozen"]>=15 and active>=4 and all(totals[f"posterior/{op}"]>=12 for op in ops)
              and sum(totals[f"posterior/{op}"]-totals[f"release/{op}"] for op in ops)>=0)
    return dict(pointsOutOf24=totals, normalGamesWithWeightedPasses=active, eligibleForConfirmation=passed)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--plan",required=True,type=Path)
    p.add_argument("--game",type=int)
    args=p.parse_args()
    plan=read(args.plan)
    if args.game is None:
        matches.run(plan,args.plan.resolve(),"posterior",ARCHIVE,build,lambda rows:summarize(plan,rows))
    else:
        with patch.object(roster_match,"closed_audit",audited_result), patch.object(prior,"activation",activation):
            prior.game(plan,args.game)

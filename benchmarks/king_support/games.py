"""Frozen 32-root cohort, with paired reranking and historical opponent controls."""
import argparse
from collections import defaultdict
import os
from pathlib import Path
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
from benchmarks.king_posterior.study import activation as parent_activation
from benchmarks.king_support.playing_build import ARCHIVE, build
from benchmarks.live_belief import matches
from benchmarks.live_belief.study import audited_result
from benchmarks.misty_goal_roster import match as roster
from benchmarks.search_value_checkpoint import study as prior
from benchmarks.submission_composition.study import read


def activation(rows, arm):
    counts = parent_activation(rows,"release" if arm=="release" else "posterior")
    counts.update(used=0, changedCoverage=0, appliedDuringSolve=0)
    for r in rows:
        assert ("kingSupport" in r) == (arm=="support")
        info = r.get("kingSupport")
        if not info or not info["used"]:
            continue
        assert info["pool"] == min(1000,r["currentWorlds"])
        assert 1 < info["locations"] <= 64 and 1 <= info["represented"] <= min(32,info["locations"])
        assert info["locations"] > 32 or info["represented"] == info["locations"]
        assert info["seconds"] <= .040
        counts["used"] += 1
        counts["changedCoverage"] += info["represented"] > info["originalLocations"]
        counts["appliedDuringSolve"] += r["kingPosterior"]["weightedPasses"] > 0
    return counts


def summarize(plan, rows):
    cells = defaultdict(dict)
    used_games = 0
    for row in rows:
        if row["stage"] != "population":
            continue
        arm,op = row["arm"],row["opponent"]
        cells[arm,op][row["seed"],row["color"]] = row["score"]
        if arm == "support":
            result = read(ROOT/plan["output"]/arm/row["id"]/"game/activation.json")
            used_games += result["appliedDuringSolve"] > 0
    assert len(cells) == 6
    for (arm,op),cell in cells.items():
        assert len(cell)==24 and all((s,"white") in cell and (s,"black") in cell for s,_ in cell)
        if arm=="support":
            assert cell.keys()==cells["rerank" if op=="frozen" else "release",op].keys()
    points={"/".join(k):sum(v.values()) for k,v in cells.items()}
    historic=("auxiliary","misty-opening")
    passed=(used_games>=4 and points["support/frozen"]>=15 and points["support/frozen"]>=points["rerank/frozen"]
            and all(points["support/"+op]>=12 for op in historic)
            and sum(points["support/"+op]-points["release/"+op] for op in historic)>=0)
    return dict(pointsOutOf24=points, appliedGames=used_games, qualified=passed)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--plan",required=True,type=Path)
    parser.add_argument("--game",type=int)
    args=parser.parse_args()
    plan=read(args.plan)
    os.environ.update(OMP_NUM_THREADS="1",OPENBLAS_NUM_THREADS="1",MKL_NUM_THREADS="1",CUDA_VISIBLE_DEVICES="")
    if args.game is None:
        matches.run(plan,args.plan.resolve(),"support",ARCHIVE,build,lambda rows:summarize(plan,rows))
    else:
        with patch.object(roster,"closed_audit",audited_result), patch.object(prior,"activation",activation):
            prior.game(plan,args.game)

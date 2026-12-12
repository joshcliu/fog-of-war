"""Compare the playable tactical frontier package with v5 on fresh, balanced games."""
import argparse
from collections import Counter
import os
from pathlib import Path
import sys
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
if __name__ == "__main__":
    os.environ.update(OMP_NUM_THREADS="1",OPENBLAS_NUM_THREADS="1",MKL_NUM_THREADS="1",CUDA_VISIBLE_DEVICES="")
from benchmarks.live_belief import matches
from benchmarks.live_belief.study import audited_result
from benchmarks.misty_goal_roster import match as roster_match
from benchmarks.search_value_checkpoint import study as prior
from benchmarks.submission_composition.study import read
from benchmarks.tactical_frontier.build import ARCHIVE, build


def activation(rows,arm):
    assert rows and arm in ("frontier","release")
    totals=Counter()
    for row in rows:
        enabled=arm=="frontier"
        assert ("liveBelief" in row)==enabled and ("tacticalFrontier" in row)==enabled
        totals["decisions"]+=1
        totals["emergencies"]+=row["source"]=="emergency"
        if enabled:
            stats=row["tacticalFrontier"]
            assert set(stats)=={"offers","slots","replaced","same","stale"}
            assert all(type(v) is int and v>=0 for v in stats.values())
            assert stats["slots"]==stats["replaced"]+stats["same"]+stats["stale"]<=stats["offers"]
            totals.update(stats)
    return dict(totals)


def summarize(plan,rows):
    cells={}
    active=0
    for g in rows:
        if g["stage"]!="population":
            continue
        arm,opponent=g["arm"],g["opponent"]
        cell=cells.setdefault(arm+"/"+opponent,{})
        key=g["seed"],g["color"]
        assert key not in cell and g["score"] in (0,.5,1)
        cell[key]=g["score"]
        if arm=="frontier":
            info=read(ROOT/plan["output"]/arm/g["id"]/"game/activation.json")
            active+=info["replaced"]>0
    assert len(cells)==5
    for cell in cells.values():
        assert len(cell)==24 and all((s,c) in cell for s,_ in cell for c in ("white","black"))
    for op in ("auxiliary","misty-opening"): assert cells["frontier/"+op].keys()==cells["release/"+op].keys()
    points={k:sum(v.values()) for k,v in cells.items()}
    diffs=[points["frontier/"+op]-points["release/"+op] for op in ("auxiliary","misty-opening")]
    passed=points["frontier/frozen"]>=15 and active>=4 and sum(diffs)>=0 and all(points["frontier/"+op]>=12 for op in ("auxiliary","misty-opening"))
    return dict(pointsOutOf24=points,normalGamesActivated=active,eligibleForConfirmation=passed)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--plan",type=Path,required=True)
    parser.add_argument("--game",type=int)
    args=parser.parse_args()
    plan=read(args.plan)
    if args.game is None:
        matches.run(plan,args.plan.resolve(),"frontier",ARCHIVE,build,lambda rows:summarize(plan,rows))
    else:
        with patch.object(roster_match,"closed_audit",audited_result), patch.object(prior,"activation",activation):
            prior.game(plan,args.game)

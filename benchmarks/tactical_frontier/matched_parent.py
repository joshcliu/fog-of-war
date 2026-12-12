"""Fill the missing Live Belief comparison arm on the exact registered tournament seeds."""
import argparse
from collections import defaultdict
import os
from pathlib import Path
import sys
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
if __name__=="__main__":
    os.environ.update(OMP_NUM_THREADS="1",MKL_NUM_THREADS="1",OPENBLAS_NUM_THREADS="1",CUDA_VISIBLE_DEVICES="")
from benchmarks.live_belief import matches
from benchmarks.live_belief.study import activation,audited_result
from benchmarks.misty_goal_roster import match as roster_match
from benchmarks.persistent_opponent.package_repair import wire
from benchmarks.search_value_checkpoint.review import interval
from benchmarks.search_value_checkpoint import study as prior
from benchmarks.submission_composition.study import read,save,sha,unpack

ARCHIVE="fogitos-live-belief-rc1.zip"


def prepare(p,out):
    original=ROOT/p["frozenParent"]
    target=out/ARCHIVE
    os.link(original,target)
    unpack(target,out/"live/package",p["remoteHashes"][p["frozenParent"]])
    game=wire(ROOT/p["python"],out/"live/package",out/"wire.jsonl",p["wireSeed"])
    assert read(out/"wire.launch.json")["candidate"]==p["labels"]["live"]
    record=dict(archive=sha(target),wire=game)
    save(out/"qualification.json",record)
    return record


def compare(p,rows):
    prior_out=ROOT/p["priorOutput"]
    old_plan=read(prior_out/"protocol.json")
    groups=defaultdict(dict)
    for g in rows:
        key=(g["seed"],g["color"])
        op=g["opponent"]
        assert g["arm"]=="live" and g["stage"]=="population" and key not in groups[op]
        old=next(s for s in old_plan["games"] if s["stage"]=="population" and s["arm"]=="frontier" and
                 (s["seed"],s["color"],s["opponent"])==(*key,op))
        frozen=read(prior_out/"frontier"/old["id"]/"game/summary.json")
        assert g["failure"] is None and frozen["failure"] is None
        groups[op][key]=[g["score"],frozen["score"]]
    assert set(groups)=={"frozen","auxiliary","misty-opening"}
    report={}
    for op,cell in groups.items():
        seeds=sorted({s for s,c in cell})
        assert len(seeds)==12 and all((s,c) in cell for s in seeds for c in ("white","black"))
        points=[sum(v[i] for v in cell.values()) for i in (0,1)]
        deltas={s:sum(cell[s,c][1]-cell[s,c][0] for c in ("white","black"))/2 for s in seeds}
        report[op]=dict(parent=points[0],frontier=points[1],outOf=24,pairedDifference=interval(deltas))
    return dict(comparisons=report,diagnosticOnly=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--plan",type=Path,required=True)
    parser.add_argument("--game",type=int)
    args=parser.parse_args()
    p=read(args.plan)
    if args.game is None:
        original=matches.schedule
        # This runner uses an already qualified binary and has only the missing
        # normal-clock matches. An empty stage never allocates a thread pool.
        def schedule(indices,lanes,worker,publish):
            return original(indices,lanes,worker,publish) if indices else []
        with patch.object(matches,"schedule",schedule):
            matches.run(p,args.plan.resolve(),"live",ARCHIVE,prepare,lambda rows:compare(p,rows))
    else:
        with patch.object(roster_match,"closed_audit",audited_result),patch.object(prior,"activation",activation):
            prior.game(p,args.game)

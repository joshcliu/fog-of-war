"""Confirm the existing Linux Wide Refinement archive on 50 fresh color pairs."""
import argparse
from collections import Counter, defaultdict
import os
from pathlib import Path
import shutil
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
if __name__ == "__main__":
    os.environ.update(OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1", CUDA_VISIBLE_DEVICES="")

from benchmarks.compiled_reach import wide_matches as wide
from benchmarks.search_value_checkpoint.review import interval
from benchmarks.submission_composition.study import read, save, sha, unpack


def frozen(plan, out):
    archive=ROOT/plan["sourceArchive"]
    expected=plan["remoteHashes"][plan["sourceArchive"]]
    report=read(archive.parent/"review.json")
    assert report["eligibleForConfirmation"] and report["points"]==15 and report["archive"]==expected
    assert sha(archive)==expected and sha(ROOT/plan["archives"]["release"])==plan["v5Hash"]
    dest=out/wide.ARCHIVE
    shutil.copyfile(archive,dest)
    unpack(dest,out/"wide/package",expected)
    result=dict(archive=expected, release=plan["v5Hash"], screen=report["points"], unchanged=True)
    save(out/"qualification.json",result)
    return result


def review(plan, games):
    assert len(games)==104 and {g["id"] for g in games}=={g["id"] for g in plan["games"]}
    paired=defaultdict(dict)
    wdl=Counter()
    per_color=Counter()
    full=at_target=decisions=emergencies=0
    for g in games:
        assert not g["failure"]
        if g["stage"]=="safety":
            continue
        assert g["color"] not in paired[g["seed"]]
        paired[g["seed"]][g["color"]]=g["score"]
        wdl[{0:"losses",.5:"draws",1:"wins"}[g["score"]]]+=1
        per_color[g["color"]]+=g["score"]
        rows=wide.prior.metrics(ROOT/plan["output"]/"wide"/g["id"]/"game/candidate.jsonl")
        for r in rows:
            decisions+=1
            emergencies+=r["source"]=="emergency"
            if len(r["roots"])==128:
                full+=1
                at_target+=r["iterations"]>=608
    assert len(paired)==50 and all(set(v)=={"black","white"} for v in paired.values())
    ci=interval({s:sum(v.values())/2 for s,v in paired.items()})
    pts=sum(per_color.values())
    return dict(points=pts,normalGames=100,wdl=dict(wdl),byColor=dict(per_color),scoreInterval=ci,
                fullWidth=full,fullAt608=at_target,decisions=decisions,emergencies=emergencies,
                eligibleForReplication=pts>=60 and ci["paired95"][0]>.5)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--plan",type=Path,required=True)
    parser.add_argument("--game",type=int)
    args=parser.parse_args()
    p=read(args.plan)
    if args.game is None:
        wide.matches.run(p,args.plan.resolve(),"wide",wide.ARCHIVE,frozen,lambda games:review(p,games))
    else:
        with patch.object(wide.live,"strict_audit",wide.audit), patch.object(wide.roster,"closed_audit",wide.live.audited_result), patch.object(wide.prior,"activation",wide.activation):
            wide.prior.game(p,args.game)

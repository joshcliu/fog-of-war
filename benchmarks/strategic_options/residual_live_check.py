"""Four engineering games to exercise the verified archive through tournament stdin/stdout."""
import argparse
from collections import Counter
import os
from pathlib import Path
import shutil
import sys
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.live_belief import matches
from benchmarks.live_belief.study import audited_result
from benchmarks.misty_goal_roster import match as roster
from benchmarks.search_value_checkpoint import study as prior
from benchmarks.submission_composition.study import read,save,sha,unpack

ARCHIVE="fogitos-32-plus-96-private-search-rc1.zip"


def build(plan,out):
    qa=ROOT/plan["qualification"]
    report=read(qa/"review.json")
    assert report["manifest"]==plan["expectedLinuxManifest"] and report["otherPayloadHash"]==plan["otherPayloadHash"]
    assert report["identicalParameterMembers"]==50
    assert report["defaultOffParity"] and report["privateProbe"]["integratedDecisions"]==8
    source=qa/ARCHIVE
    assert sha(source)==report["archive"]
    dest=out/ARCHIVE;shutil.copyfile(source,dest)
    unpack(dest,out/"checked/package",report["archive"])
    receipt=dict(archive=sha(dest),qualification=sha(qa/"review.json"),manifest=report["manifest"])
    save(out/"qualification.json",receipt)
    return receipt


def activation(rows,arm):
    totals=Counter()
    for r in rows:
        assert ("residualSearch" in r)==(arm=="checked")
        if arm=="release":continue
        q=r["residualSearch"]
        assert "error" not in q and not q.get("deliveryLate") and q["move"]==r["move"]
        totals["decisions"]+=1
        totals[q["source"]]+=1
        if q["source"]!="native":
            stage=q["stages"][-1]
            assert r["error"] is None and q["actions"][stage["choice"]]==r["move"]
            assert stage["seconds"]<q["headroomAtStart"]-.049 and r["decisionSeconds"]<r["budgetSeconds"]
            totals["differentFromV5"]+=q["actions"][0]!=q["move"]
    return dict(totals)


def summarize(p,rows):
    assert len(rows)==4 and all(not r["failure"] for r in rows)
    by_stage={}
    for stage in ("safety","population"):
        games=[r for r in rows if r["stage"]==stage]
        assert {r["color"] for r in games}=={"white","black"} and len({r["seed"] for r in games})==1
        totals=Counter()
        for r in games:
            totals.update(read(ROOT/p["output"]/"checked"/r["id"]/"game/activation.json"))
        by_stage[stage]=dict(moves=dict(totals),points=sum(r["score"] for r in games),games=len(games))
    return dict(perStage=by_stage,wideExercised=by_stage["population"]["moves"].get("checked 128",0)>0,engineeringGamesOnly=True)


if __name__=="__main__":
    ap=argparse.ArgumentParser();ap.add_argument("--plan",type=Path,required=True);ap.add_argument("--game",type=int)
    args=ap.parse_args();p=read(args.plan)
    os.environ.update(OPENBLAS_NUM_THREADS="1",OMP_NUM_THREADS="1",MKL_NUM_THREADS="1",CUDA_VISIBLE_DEVICES="")
    if args.game is None:
        matches.run(p,args.plan.resolve(),"checked",ARCHIVE,build,lambda rows:summarize(p,rows))
    else:
        with patch.object(roster,"closed_audit",audited_result),patch.object(prior,"activation",activation):
            prior.game(p,args.game)

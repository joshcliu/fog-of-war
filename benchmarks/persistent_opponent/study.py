"""Build, qualify and play the frozen checkpoint with the historical opponent roster."""
import argparse
from pathlib import Path
import json
import sys
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.persistent_opponent.build import ARCHIVE,NAME,build
from benchmarks.submission_composition import study as base
from benchmarks.submission_composition.study import read,save,sha


def verify_game(match,index):
    base.play(match,index)
    spec=match["games"][index]
    folder=ROOT/match["output"]/spec["id"]/"game"
    assert read(folder/"candidate.launch.json")["candidate"]==NAME
    rows=[json.loads(s) for s in (folder/"candidate.jsonl").open()]
    records=[r["persistentOpponent"] for r in rows]
    assert all(r["fixedPrior"]==.5 and r["strategicPrior"]==.5 and r["passes"]>=0 for r in records)
    assert any(r["passes"]>0 for r in records)
    save(folder/"typed-activation.json",dict(decisions=len(rows),active=sum(r["passes"]>0 for r in records),
         passes=sum(r["passes"] for r in records),empty=sum(r["currentWorlds"]==0 for r in rows)))


def run(plan):
    out=ROOT/plan["output"]
    with compute_slot(plan["id"]+" portable Linux build and native verification"):
        out.mkdir(exist_ok=False)
        save(out/"protocol.json",plan)
        artifacts=out/"build";artifacts.mkdir()
        try:
            build(plan,artifacts)
            qualification=read(artifacts/"qualification.json")
            assert qualification["passed"] and qualification["archive"]==sha(artifacts/ARCHIVE)
            match=dict(plan,output=str((out/"games").relative_to(ROOT)),archive=str((artifacts/ARCHIVE).relative_to(ROOT)),
                       archiveSha256=qualification["archive"],candidateLabel=NAME)
            match["hashes"]={**plan["hashes"],match["archive"]:qualification["archive"],
                             str((artifacts/"qualification.json").relative_to(ROOT)):sha(artifacts/"qualification.json")}
            path=out/"frozen-match.json";save(path,match)
        except BaseException as exc:
            save(out/"build-failure.json",dict(error=repr(exc)))
            raise
    # The common match supervisor spawns its own entry point for each game.
    # Route the child here to require the candidate-specific activation audit.
    with patch.object(base,"__file__",__file__):
        base.study(match,path)
    with compute_slot(plan["id"]+" verify completed match and candidate identity"):
        result=read(out/"games/gate.json")
        totals={}
        for op in match["opponents"]:
            rows=[read(out/"games"/s["id"]/"game/summary.json") for s in match["games"] if s["stage"]=="population" and s["opponent"]==op]
            assert len(rows)==24 and not any(r["failure"] for r in rows)
            totals[op]=sum(r["score"] for r in rows)
        save(out/"review.json",dict(pointsOutOf24=totals,passedForFreshReleaseMatch=all(v>=15 for v in totals.values()),
             completed=len(match["games"]),gate=result,archiveSha256=qualification["archive"]))


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("--plan",required=True,type=Path);cli.add_argument("--game",type=int)
    args=cli.parse_args();plan=read(args.plan)
    if args.game is None:
        run(plan)
    else:
        verify_game(plan,args.game)

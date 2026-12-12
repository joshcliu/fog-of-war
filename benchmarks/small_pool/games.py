"""The release match harness with a candidate-specific, fully checked search width."""
from pathlib import Path
import argparse
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.submission_composition import study as base
from benchmarks.misty_goal_roster import match as roster
from benchmarks.small_pool.build import OUT
from benchmarks.submission_composition.study import read, sha


def closed_audit(replay, groups, game, specs, clock):
    assert game["failure"] is None and replay.get("failedSide") is None
    assert game["result"]==replay["result"] and game["reason"]==replay["reason"]
    assert game["plies"]==len(replay["frames"])-1
    assert replay["result"] in ("1-0","0-1","1/2-1/2")
    points = .5 if replay["result"]=="1/2-1/2" else float(replay["result"]==("1-0" if game["color"]=="white" else "0-1"))
    assert game["score"]==points
    roster.replay_truth(replay,clock)
    sides = [game["color"],"black" if game["color"]=="white" else "white"]
    report = roster.audit_game(replay,dict(zip(sides,groups)),dict(zip(sides,specs)),clock)
    for i,(spec,rows) in enumerate(zip(specs,groups)):
        assert rows
        if spec["kind"]!="bounded-misty":
            continue
        for r in rows:
            assert bool(r.get("catastropheShortcircuit",{}).get("enabled"))==("--catastrophe-shortcircuit" in spec["flags"])
            assert r["error"] is None and r["currentWorlds"]<=262144
            width = 32
            if rec:=r.get("smallPool"):
                width=rec["requested"]
                assert i==0 and 33<=width<=64 and rec["original"]==32
                assert width==r["snapshot"]["size"]==r["currentWorlds"] and r["snapshot"]["coverage"]=="exact"
                assert (rec["endpoint"],rec["digest"])==(r["endpoint"],r["digest"]) and not r["droppedContinuations"]
                assert rec["visibleRoots"]==len(set(r["roots"]))
                if r["source"]=="search":
                    assert len(r["roots"])==rec["visibleRoots"]==width
            assert len(r["roots"])<=width
            assert all(g["completed"] or g["input"]==g["output"] for g in r["guards"])
    return report


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("--plan",required=True,type=Path)
    cli.add_argument("--game",type=int)
    args=cli.parse_args()
    plan=read(args.plan)
    if args.game is None:
        qualification=read(ROOT/"results"/(plan["id"]+"-preflight")/"qualification.json")
        assert qualification["passed"] and qualification["archive"]==plan["archiveSha256"]==sha(OUT)
        # The original scheduler invokes its own file for each child. Use this entry
        # so that the same candidate-specific width audit runs on every lane.
        with patch.object(base,"__file__",__file__):
            base.study(plan,args.plan)
    else:
        with patch.object(roster,"closed_audit",closed_audit):
            base.play(plan,args.game)

"""Audit live search participation and clocks on the completed small-pool tournament."""
from collections import Counter, defaultdict
from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
from referee import FowBoard, observation, fow_moves, position_key
from benchmarks.submission_composition.study import read, sha, save
from benchmarks.compute_slot import compute_slot

ID="sketch5-complete-small-pool-2026-11-14-rc1"


def audit():
    base=ROOT/"results"/ID
    plan=read(base/"protocol.json")
    assert plan==read(ROOT/"benchmarks/plans"/(ID+".json"))
    assert sha(ROOT/plan["archive"])==plan["archiveSha256"]
    assert read(base/"inputs-before.json")==read(base/"inputs-after.json")
    assert read(base/"gate.json")["completed"] and read(base/"startup-audit.json")["initializations"]==104
    groups=defaultdict(Counter)
    records=[]
    examples=[]
    for s in plan["games"]:
        folder=base/s["id"]/"game"
        score=read(folder/"summary.json")
        assert score["failure"] is None and read(folder/"audit.json")["passed"]
        assert read(folder/"candidate.launch.json")["candidate"]=="Fogitos Complete Small Pool RC1"
        telemetry=list(map(json.loads,(folder/"candidate.jsonl").read_text().splitlines()))
        frames=read(folder/"replay.json")["frames"]
        states={}
        b=FowBoard()
        white=s["color"]=="white"
        for f,nxt in zip(frames,frames[1:]):
            if b.turn==white:
                states[f["ply"]]=b.copy(stack=False)
            b.push_uci(nxt["move"])
        assert len(telemetry)==len(states)
        expanded=[]
        finish=Counter()
        for row in telemetry:
            board=states[row["ply"]]
            assert row["move"]==frames[row["ply"]+1]["move"]
            assert observation(board,white)==frames[row["ply"]][s["color"]]
            rec=row.get("smallPool")
            if rec is None:
                continue
            assert rec["digest"]==row["digest"] and rec["endpoint"]==row["endpoint"]
            size=rec["requested"]
            assert row["snapshot"]["coverage"]=="exact" and row["currentWorlds"]==size
            assert 33<=size<=64 and not row["droppedContinuations"] and rec["original"]==32
            roots=row["roots"]
            assert rec["visibleRoots"]==len(set(roots))
            if row["source"]=="search" and row["iterations"]>0:
                assert len(roots)==len(set(roots))==size
                compatible=[FowBoard(fen) for fen in roots]
                for b in compatible:
                    assert b.turn==white and observation(b,white)==observation(board,white)
                finish["completed"]+=1
                expanded.append(dict(ply=row["ply"],worlds=size,move=row["move"],iterations=row["iterations"],
                                     truthRepresented=any(position_key(b)==position_key(board) for b in compatible),
                                     seconds=row["decisionSeconds"]))
            finish["requests"]+=1
            finish["interrupted"]+=int(row["searchInterrupted"])
        group=groups[s["stage"]+"/"+s["opponent"]]
        group.update(finish)
        group["games"]+=1
        group["affectedGames"]+=int(bool(expanded))
        group["emergency"]+=sum(r["source"]=="emergency" for r in telemetry)
        group["turns"]+=len(telemetry)
        group["gamePoints"]+=score["score"]
        group[s["color"]+"Points"]+=score["score"]
        group["truthPresent"]+=sum(e["truthRepresented"] for e in expanded)
        records.append(dict(id=s["id"],seed=s["seed"],stage=s["stage"],op=s["opponent"],color=s["color"],points=score["score"],
                            trace=sha(folder/"candidate.jsonl"),replay=sha(folder/"replay.json"),applications=expanded))
    all_normal=sum(v["completed"] for k,v in groups.items() if k.startswith("population/"))
    advanced=all(v["gamePoints"]>=15 for k,v in groups.items() if k.startswith("population/")) and all_normal>0
    result=dict(archive=plan["archiveSha256"],groups=groups,forfeits=0,advance=advanced,records=records)
    save(ROOT/"results/complete-small-pool-rc1-audit.json",result)
    print(json.dumps({k:v for k,v in result.items() if k!="records"},indent=2))


if __name__=="__main__":
    with compute_slot("audit small-pool playing checkpoint"):
        audit()

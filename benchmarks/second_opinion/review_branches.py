"""Replay every finished paired branch independently and verify clocks, actions and outcomes."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.correction_returns.branch import position
from benchmarks.second_opinion.continuations import compare
from benchmarks.submission_composition.study import read,save
from referee import outcome,position_key,fow_moves


def review(folder):
    p=read(folder/"protocol.json")
    reports=read(folder/"rows.json")
    assert compare(p,reports)==read(folder/"comparison.json")
    reasons=Counter()
    counts=Counter()
    stories=[]
    for r in reports:
        j=r["job"]
        c=p["cases"][str(j["parent"])]
        d=folder/f"branch-{j['index']:04d}"
        assert read(d/"result.json")==r
        board,reps,clocks,_=position(p,c)
        moves=list(map(json.loads,(d/"moves.jsonl").read_text().splitlines()))
        assert moves[0]["move"]==c["actions"][j["action"]] and moves[0]["elapsed"]==c["rootSeconds"]
        assert len(moves)==r["plies"] and moves[0]["source"]=="forced"
        for m in moves:
            seat=int(not board.turn)
            assert m["move"] in {a.uci() for a in fow_moves(board)} and 0<=m["elapsed"]<clocks[seat]
            clocks[seat]+=2.-m["elapsed"]
            assert all(abs(a-b)<1.e-6 for a,b in zip(clocks,m["clocks"]))
            board.push_uci(m["move"])
            reps[position_key(board)]+=1
            counts[m["source"]]+=1
        end=outcome(board,reps)
        assert end==(r["result"],r["reason"]) if r["status"]=="complete" else end is None and len(moves)==p["maxSuffixPlies"]
        assert all(abs(a-b)<1.e-6 for a,b in zip(clocks,r["clocks"]))
        reasons[r["reason"]]+=1
        stories.append(dict(index=j["index"],parent=c["originGame"],opponent=j["opponent"],repeat=j["repeat"],
                            action=moves[0]["move"],result=r["result"],plies=r["plies"],lastMoves=[m["move"] for m in moves[-3:]]))
    save(folder/"independent-review.json",dict(branches=len(reports),reasons=reasons,sourceCounts=counts,
                                               verifiedLegalPlies=sum(counts.values()),stories=stories))

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("folder",type=Path)
    with compute_slot("replay terminal outcomes and paired branch clocks"):
        review(parser.parse_args().folder)

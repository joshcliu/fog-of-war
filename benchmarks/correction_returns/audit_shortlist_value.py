"""Independently replay private-policy branches before accepting a checkpoint result."""
from collections import Counter
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
from referee import fow_moves,outcome,position_key
from benchmarks.compute_slot import compute_slot
from benchmarks.continuation_value.actor_v3 import digest
from benchmarks.correction_returns.branch import position
from benchmarks.correction_returns.shortlist_value import compare
from benchmarks.submission_composition.study import read,save,sha

NAME="sketch5-public-shortlist-value-2026-11-14-v1"


def audit():
    plan=read(ROOT/"benchmarks/plans"/(NAME+".json"))
    folder=ROOT/plan["output"]
    assert plan==read(folder/"protocol.json")
    pins=read(folder/"pins.json")
    assert all(pins[k]==v for k,v in {**plan["hashes"],**plan["remoteHashes"]}.items())
    states={case["index"]:position(plan,case) for case in plan["cases"].values()}
    for k,v in plan["hashes"].items():
        assert sha(ROOT/k)==v
    rows=[]
    sources,endings=Counter(),Counter()
    for j in plan["jobs"]:
        c=plan["cases"][str(j["parent"])]
        branch=folder/f"branch-{j['index']:04d}"
        r=read(branch/"result.json")
        assert r["job"]==j and read(branch/"execution/execution.json")["returncode"]==0
        initial,repetitions,initial_clocks,private=states[j["parent"]]
        board, reps, clocks=initial.copy(stack=False),repetitions.copy(),initial_clocks.copy()
        for side,prefix in private.items():
            assert read(branch/side/"exit.json")["returncode"]==0
            assert r["receipt"][side]["history"]==digest({k:prefix[k] for k in ("observations","ownMoves")})
        with (branch/"moves.jsonl").open() as file:
            moves=list(map(json.loads,file))
        assert moves and len(moves)==r["plies"]
        assert (moves[0]["source"],moves[0]["move"],moves[0]["elapsed"])==("forced",c["actions"][j["action"]],c["rootSeconds"])
        for event in moves:
            assert outcome(board,reps) is None
            turn=int(not board.turn)
            elapsed=event["elapsed"]
            assert 0<=elapsed<clocks[turn]
            clocks[turn]+=2.-elapsed
            assert all(abs(a-b)<1e-7 for a,b in zip(clocks,event["clocks"],strict=True))
            move=chess.Move.from_uci(event["move"])
            assert move in fow_moves(board)
            board.push(move)
            reps[position_key(board)]+=1
            sources[event["source"]]+=1
        end=outcome(board,reps)
        assert end or r["plies"]==plan["maxSuffixPlies"]
        assert (r["result"],r["reason"])==(end if end else ("*","suffix ply limit"))
        assert clocks==r["clocks"] and r["status"]==("complete" if end else "censored")
        endings[r["reason"]]+=1
        rows.append(r)
    assert rows==read(folder/"rows.json")
    independently_recomputed=compare(plan,rows)
    published=read(folder/"comparison.json")
    # Linux and macOS numerical libraries can round the two fitted coefficients differently.
    assert all(independently_recomputed[k]==published[k] for k in ("passed","testOpened","branches","statuses"))
    if published["testOpened"]:
        assert published["switches"]==independently_recomputed["switches"]
        assert all(independently_recomputed["test"][o]["keepSwitchSelectedPoints"]==v["keepSwitchSelectedPoints"]
                   for o,v in published["test"].items())
    save(ROOT/"results/public-shortlist-independent-replay-2026-11-14.json",dict(branches=len(rows),sources=sources,
         endings=endings,actorNonzeroExits=0,passed=published["passed"],testOpened=published["testOpened"],
         rowsSha=sha(folder/"rows.json"),comparisonSha=sha(folder/"comparison.json")))


if __name__=="__main__":
    with compute_slot("independent terminal, clock and wire audit for public shortlist"):
        audit()

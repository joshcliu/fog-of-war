"""Recheck saved recovery receipts against the course referee and measure real-board support after sealing."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
from referee import FowBoard,fow_moves,observation,outcome,position_key
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha


def board_text(board):
    return "".join(board.piece_at(s).symbol() if board.piece_at(s) else "-" for s in range(64))


def step(starts,receipt,frames,ply,side,steps):
    ends=[]
    for record in receipt["witnesses"]:
        board,past=starts[record["parent"]]
        board=board.copy(stack=False)
        counts=past.copy()
        assert len(record["moves"])==steps
        for i,move in enumerate(record["moves"]):
            assert outcome(board,counts) is None and observation(board,side=="white")==frames[ply+i][side]
            assert chess.Move.from_uci(move) in fow_moves(board)
            if board.turn==(side=="white"):assert frames[ply+i+1]["move"]==move
            board.push_uci(move);counts[position_key(board)]+=1
            assert observation(board,side=="white")==frames[ply+i+1][side]
        assert outcome(board,counts) is None
        assert board.fen(en_passant="fen",promoted=True)==record["fen"]
        ends.append((board,counts))
    assert len(ends)==receipt["endpoints"]
    return ends


def run(source,output):
    results=read(source/"review.json")
    assert sha(source/"sealed.json")==results["sealed"] and sha(source/"cases.json")==results["inputs"]
    cases={c["id"]:c for c in read(source/"cases.json")}
    totals={};details=[]
    for r in read(source/"sealed.json"):
        if r.get("missing"):continue
        c=cases[r["id"]];start,end=c["begin"],c["end"];side=c["side"]
        replay=ROOT/c["source"]/"replay.json"
        assert sha(replay)==c["replayHash"]
        frames=read(replay)["frames"]
        initial=[]
        for fen in c["roots"]:
            b=FowBoard(fen)
            assert observation(b,side=="white")==frames[start][side]
            initial.append((b,Counter({position_key(b):1})))
        truth_in_roots=any(board_text(b)==frames[start]["board"] for b,_ in initial)
        for arm,rec in r["arms"].items():
            stats=totals.setdefault(r["split"]+"/"+arm,Counter())
            stats["eligible"]+=1
            stats["realPlacementInStartingPanel"]+=truth_in_roots
            pos=step(initial,rec["initial"],frames,start,side,end-start)
            stats["initialWitnesses"]+=len(pos)
            stats["realPlacementAtOnset"]+=any(board_text(b)==frames[end]["board"] for b,_ in pos)
            stats["emptyWithNoBeamTruncation"]+=not pos and rec["initial"]["truncatedLevels"]==0 and not rec["initial"]["interrupted"]
            stats["deadlineInterrupted"]+=rec["initial"]["interrupted"]
            stats["caseWithDiscriminatingTruncation"]+=rec["initial"]["rankedTruncations"]>0
            for t,seq in enumerate(rec["follow"]):
                pos=step(pos,seq,frames,end+2*t,side,2)
                stats["followWitnesses"]+=len(pos)
            details.append(dict(id=r["id"],arm=arm,split=r["split"],actualPlacementInInitialPanel=truth_in_roots,
                reached=bool(rec["initial"]["endpoints"]),twoTurns=len(rec["follow"])==2 and bool(rec["follow"][-1]["endpoints"])))
    output.mkdir(exist_ok=False)
    save(output/"review.json",dict(source=results["sealed"],totals=totals,cases=details))
    print(json.dumps(totals))


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("source",type=Path);parser.add_argument("output",type=Path)
    args=parser.parse_args()
    with compute_slot("independently replay sealed legal histories against the course referee"):
        run(args.source,args.output)

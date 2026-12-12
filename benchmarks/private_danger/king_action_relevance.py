"""Determine which hidden-square misses change an immediate own-king hazard."""
from collections import Counter
import json
from pathlib import Path
import sys

import chess

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from referee import FowBoard
from benchmarks.compute_slot import compute_slot
from benchmarks.private_danger.histogram import king_square
from benchmarks.private_danger.predict import proposals
from benchmarks.submission_composition.study import read, save

ORIGIN="sketch5-private-king-census-2026-11-14-rc1"


def evaluate(spec):
    folder=ROOT/"results"/ORIGIN/spec["id"]/"game"
    assert read(folder/"audit.json")["passed"]
    frames=read(folder/"replay.json")["frames"]
    rows={r["ply"]:r for r in map(json.loads,(folder/"candidate.jsonl").read_text().splitlines())}
    board=FowBoard()
    white=spec["color"]=="white"
    counts=Counter()
    leads=[]
    for i,f in enumerate(frames):
        row=rows.get(i)
        if row and row["source"]=="search" and row.get("privateKingCensus") and row["roots"]:
            enemy=board.king(not white)
            small={king_square(fen,"k" if white else "K") for fen in row["roots"]}
            broad=row["privateKingCensus"]
            keys={int(k) for k in broad["halfA"]}|{int(k) for k in broad["halfB"]}
            if f[spec["color"]][enemy]=="?" and enemy not in small and enemy in keys:
                counts["squareRecovered"]+=1
                original=board.king(white)
                counts["withinTwoKingSteps"]+=chess.square_distance(original,enemy)<=2
                legal_king=[]
                for uci in row["kingGuard"]["counts"]:
                    m=chess.Move.from_uci(uci)
                    if m.from_square==original and chess.square_distance(m.to_square,enemy)==1:
                        legal_king.append(uci)
                counts["legalKingCouldEnterContact"]+=bool(legal_king)
                moves=proposals(row)
                if any(m in legal_king for m in moves):
                    counts["shortlistedKingCouldEnterContact"]+=1
                    if row["move"] in legal_king:counts["playedKingEnteredContact"]+=1
                    leads.append(dict(ply=i,move=row["move"],riskMoves=[m for m in moves if m in legal_king],enemySquare=chess.square_name(enemy)))
        if i+1<len(frames):board.push_uci(frames[i+1]["move"])
    return dict(id=spec["id"],counts=counts,examples=leads)


if __name__=="__main__":
    with compute_slot("identify king contact decisions among broader-sample recoveries"):
        plan=read(ROOT/"results"/ORIGIN/"protocol.json")
        games=[evaluate(s) for s in plan["games"] if s["stage"]=="population"]
        aggregate=sum((Counter(r["counts"]) for r in games),Counter())
        previous=read(ROOT/"results/private-king-census-rc1-audit.json")
        assert aggregate["squareRecovered"]==previous["counts"]["regained"]
        save(ROOT/"results/private-king-census-action-relevance.json",dict(totals=aggregate,games=games))
        print(dict(aggregate))

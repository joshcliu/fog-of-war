"""Audit the first decision that differed in each matched whole game, with private predictions preserved."""
from collections import Counter
from pathlib import Path
import json
import sys
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
from referee import FowBoard, observation
from benchmarks.compute_slot import compute_slot
from benchmarks.plan_returns.filter_fit import PLAN, weights
from benchmarks.plan_returns.filter_games import inputs
from benchmarks.submission_composition.study import read, save
from research.private_move_filter import MoveFilter


def replay_filter(white, moves, model):
    board = FowBoard()
    actors = [MoveFilter(white,model,h) for h in (False,True)]
    for move in [*moves,None]:
        text = observation(board,white)
        for a in actors:a.observe(text)
        if move is None:break
        action = chess.Move.from_uci(move)
        if board.turn==white:
            for a in actors:a.record_move(action)
        board.push(action)
    return board,actors


def audit():
    p = read(PLAN); out,_,_=inputs(p)
    model = weights(out/"model.npz")
    changes = []
    counts = {}
    for d in ("factored","imitation"):
        groups = [[json.loads(s) for s in (out/f"{team}-{d}.jsonl").open()] for team in ("starting","recurrent")]
        summary = Counter()
        for a,b in zip(*groups,strict=True):
            assert a["seeds"]==b["seeds"] and a["white"]==b["white"]
            if a["moves"]==b["moves"]:
                assert a["points"]==b["points"]
                continue
            i = next(i for i,(l,r) in enumerate(zip(a["moves"],b["moves"])) if l!=r)
            board,actors = replay_filter(a["white"],a["moves"][:i],model)
            assert board.turn==a["white"]
            moves = [chess.Move.from_uci(row["moves"][i]) for row in (a,b)]
            risks = [actor.risk(moves).tolist() for actor in actors]
            danger = []
            for m in moves:
                board.push(m)
                danger.append(board.is_attacked_by(not a["white"],board.king(a["white"])))
                board.pop()
            record=dict(defender=d,pair=a["pair"],white=a["white"],ply=i,private=observation(board,a["white"]),
                        moves=[m.uci() for m in moves],riskCurrent=risks[0],riskRecurrent=risks[1],actualDanger=danger,
                        gamePoints=[a["points"],b["points"]])
            changes.append(record)
            summary.update(firstDifferent=1,avoided=int(danger==[True,False]),introduced=int(danger==[False,True]),
                           eventualGain=int(b["points"]>a["points"]),eventualLoss=int(b["points"]<a["points"]))
        counts[d]=dict(summary)
    source=ROOT/"results/local-terminal-plan-selfplay-2026-11-16-v1/eval-170075311-factored.jsonl"
    example=next(r for r in map(json.loads,source.open()) if r["pair"]==60 and not r["white"])
    board,actors=replay_filter(False,example["moves"][:61],model)
    sq=chess.G6^56
    moves=[chess.Move.from_uci(m) for m in ("g8f7","g8h8","g8f8","g8g7")]
    witness=dict(side="black",ply=61,view=observation(board,False),moves=[m.uci() for m in moves],
                 typeOrder="no enemy,pawn,knight,bishop,rook,queen,king",
                 g6ByModel=[a.mass[sq].tolist() for a in actors],risks=[a.risk(moves).tolist() for a in actors])
    save(out/"divergences.json",dict(summary=counts,individual=changes,earlierBishopGame=witness))
    print(counts,witness,flush=True)


if __name__=="__main__":
    with compute_slot("review disagreements in matched private-filter games"):audit()

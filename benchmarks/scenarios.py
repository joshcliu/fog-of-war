"""Controlled king-danger decisions with explicit synthetic belief support.

The policy receives the same observation and prior over two possible boards,
never which board is true. These tests isolate action selection; they do NOT
measure history inference or full-game strength. Symmetries/tie seeds are
correlated variants, not independent examples for a confidence interval.
"""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'agent'),str(ROOT/'vendor/mit-starter')]
import chess
from belief import Particle
from policy import Agent
from referee import FowBoard, observation, fow_moves

TEMPLATES = [
 ('hidden-queen', '5k2/5pbp/1n1p2p1/2pPn3/1p2qN1P/1P2N1P1/3R1PK1/2B5 w - - 0 29', 'e4','a8'),
 ('hidden-rook', 'r7/6k1/8/8/8/8/1K6/8 w - - 0 1', 'a8','h8'),
 ('hidden-knight', '7k/8/8/8/4n3/8/P4K2/8 w - - 0 1', 'e4','c8'),
 ('hidden-bishop', '7k/8/7b/8/8/8/6R1/2K5 w - - 0 1', 'h6','a8'),
]


def cases():
    for label,fen,origin,target in TEMPLATES:
        a=FowBoard(fen); b=a.copy(stack=False)
        piece=b.remove_piece_at(chess.parse_square(origin)); b.set_piece_at(chess.parse_square(target),piece)
        for flip in (False,True):
            for mirror in (False,True):
                boards=[board.transform(chess.flip_horizontal) if flip else board.copy() for board in (a,b)]
                if mirror:
                    boards=[board.mirror() for board in boards]
                side=not mirror
                assert observation(boards[0],side)==observation(boards[1],side),label
                available=fow_moves(boards[0])
                safe=[]
                for move in available:
                    if all(move in fow_moves(board) and not exposed_after(board,move,side) for board in boards):
                        safe.append(move.uci())
                assert safe,label
                yield f'{label}-flip{int(flip)}-black{int(mirror)}',boards,side,safe


def exposed_after(board,move,side):
    after=board.copy(stack=False); after.push(move)
    king=after.king(side)
    return king is None or after.is_attacked_by(not side,king)


def evaluate(seed_count=20):
    records=[]
    for name,boards,side,safe in cases():
        for mode in ('random','visible','belief'):
            for seed in range(seed_count):
                agent=Agent(side,seed=seed,mode=mode)
                view=observation(boards[0],side)
                agent.tracker.observe(view)
                if agent.belief:
                    agent.belief.particles=[Particle(board,.5) for board in boards]
                    agent.belief.view=view
                move=agent.choose()
                records.append({'case':name,'policy':mode,'seed':seed,'move':move.uci(),
                                'safeAcrossSupport':move.uci() in safe})
    return records


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seeds',type=int,default=20)
    parser.add_argument('--output',type=Path,default=ROOT/'results/synthetic-scenarios.json')
    args=parser.parse_args()
    records=evaluate(args.seeds)
    summary={}
    for mode in ('random','visible','belief'):
        selected=[r for r in records if r['policy']==mode]
        summary[mode]={'safe':sum(r['safeAcrossSupport'] for r in selected),'decisions':len(selected)}
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps({'summary':summary,'templates':len(TEMPLATES),
        'note':'Seeded two-state priors; decision-only diagnostic, not end-to-end or independent trials',
        'cases':records},indent=2)+'\n')
    print(json.dumps(summary,indent=2))


if __name__=='__main__':
    main()

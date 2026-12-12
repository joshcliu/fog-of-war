"""Standalone private player; accepts the competition's observation and clock protocol."""
import argparse
import json
from pathlib import Path
import sys
import numpy as np

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from research.full_menu_player import Player
from research.private_action_returns import History,Returns


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--prior',required=True,type=Path)
    p.add_argument('--returns',required=True,type=Path)
    p.add_argument('--mode',choices=('prior','stochastic','direct','factored'),required=True)
    p.add_argument('--seed',type=int,required=True)
    p.add_argument('--metrics',type=Path,required=True)
    a=p.parse_args()
    prior=Player(a.prior)
    model=Returns(a.returns)
    rng=np.random.default_rng(a.seed)
    if sys.stdin.readline().strip()!='fow':
        raise ValueError('Expected Fog of War handshake')
    side,base,increment=sys.stdin.readline().split()
    if side not in ('w','b') or float(base)<=0 or float(increment)<0:
        raise ValueError('Invalid referee header')
    actor=History(side=='w')
    with a.metrics.open('x',buffering=1) as log:
        print('ready',flush=True)
        for raw in sys.stdin:
            line=raw.strip()
            if len(line)==64 and set(line)<=set('?-pnbrqkPNBRQK'):
                actor.observe(line)
                continue
            if line in ('quit',''):
                return
            clock=float(line)
            moves=actor.tracker.legal_moves()
            if not moves:
                raise ValueError('Referee requested a move on an empty legal menu')
            menu=actor.menu(moves,prior)
            if a.mode=='stochastic':
                weights=np.exp(menu.prior.astype(np.float64))
                idx=int(rng.choice(len(moves),p=weights/weights.sum()))
            else:
                idx=model.choices(menu)[a.mode]
            risk,factored,direct=model.predictions(menu)
            m=moves[idx]
            log.write(json.dumps(dict(ply=actor.ply,move=m.uci(),mode=a.mode,clock=clock,
                      legal=len(moves),estimatedImmediateLoss=float(risk[idx]),points=float(factored[idx]),
                      directPoints=float(direct[idx])))+'\n')
            actor.tracker.record_move(m)
            print('move '+m.uci(),flush=True)


if __name__=='__main__':
    main()

"""Seal an exploratory learned-opponent move choice, then reuse the saved paired outcomes."""
from collections import Counter
import argparse
import hashlib
import json
import math
from pathlib import Path
import random
import sys
import time
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.belief_value.data import read, save, sha
from benchmarks.compute_slot import compute_slot
from benchmarks.opponent_portfolio.frozen_model_fidelity import MODEL
from benchmarks.opponent_portfolio.rollout_opponent import RolloutOpponent
from benchmarks.opponent_portfolio.policy import line, turn, capture_choice, material
from referee import FowBoard, fow_moves, observation, position_key

PLAN=ROOT/'benchmarks/plans/sketch5-opponent-portfolio-2026-11-14-v1.json'
PICKS=ROOT/'results/opponent-portfolio-learned-sealed-2026-11-14.json'
SCORES=ROOT/'results/opponent-portfolio-learned-development-scores-2026-11-14.json'


def learned_line(fen, first, ply, draws, model):
    b=FowBoard(fen)
    side=b.turn
    before=material(b,side)
    reps=Counter({position_key(b):1})
    b.push_uci(first)
    reps[position_key(b)]+=1
    for depth in range(1,6):
        value=turn(b,side,reps)
        if value is not None:
            return value
        if depth==5:
            return max(-15,min(15,material(b,side)-before))/20.
        menu=sorted(m.uci() for m in fow_moves(b))
        view=observation(b,b.turn)
        if b.turn==side:
            action=capture_choice(view,menu)
        else:
            probabilities=model.probabilities(view,menu,b.turn,ply+depth)
            key=draws[depth//2]
            mass=0.
            action=menu[-1]
            for move in menu:
                mass+=probabilities[move]
                if key<mass:
                    action=move
                    break
        b.push_uci(action)
        reps[position_key(b)]+=1


def seal():
    model=RolloutOpponent(MODEL)
    records=[]
    for c in read(PLAN)['cases']:
        roots=random.Random(c['rootSeed']).sample(sorted(set(c['roots'])),8)
        rng=random.Random(970031+c['index'])
        draws=[[rng.random(),rng.random()] for _ in roots]
        start=time.monotonic()
        pairs=[]
        for fen,keys in zip(roots,draws):
            if time.monotonic()-start>=.15:
                break
            pair=[learned_line(fen,a,c['ply'],keys,model) for a in c['actions']]
            if time.monotonic()-start>=.15:
                break
            pairs.append(pair)
        seconds=time.monotonic()-start
        gap=sum(b-a for a,b in pairs)/len(pairs) if pairs else 0.
        records.append(dict(case=c['index'],learned=int(len(pairs)>=4 and gap>=.03),
                            lines=pairs,gap=gap,seconds=seconds,draws=draws,roots=roots))
    save(PICKS,dict(protocol=sha(PLAN),model=sha(MODEL),implementation=sha(Path(__file__)),
                    description='Exploratory reuse of 16 development comparison families. Maximum eight paired roots and 150 ms. Two shared uniform draws per root for the two opponent turns. Zero-tuning and no promotion from these families.',records=records))
    print('sealed',len(records),'cases')


def score():
    sealed=read(PICKS)
    assert sealed['protocol']==sha(PLAN) and sealed['implementation']==sha(Path(__file__))
    folder=ROOT/read(PLAN)['output']
    outputs=read(folder/'comparison.json')
    picks={r['case']:r for r in sealed['records']}
    panel=[]
    sums=Counter()
    for row in outputs['panel']:
        p=picks[row['case']]
        changes=p['learned']
        original=row['choices']
        for style,gaps in row['gaps'].items():
            for arm,choice in dict(original=0,single=original['single'],portfolio=original['portfolio']).items():
                sums[style+'Minus'+arm.title()]+=(changes-choice)*sum(gaps)
        panel.append(dict(case=row['case'],learned=changes,original=0,single=original['single'],
                          portfolio=original['portfolio'],gaps=row['gaps']))
    save(SCORES,dict(picks=sha(PICKS),comparison=sha(folder/'comparison.json'),families=len(panel),
                     pointDifferences=dict(sums),panel=panel,developmentOnly=True))
    print(dict(sums))


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('stage',choices=('seal','score'))
    with compute_slot('exploratory frozen model move preferences'):
        (seal if p.parse_args().stage=='seal' else score)()

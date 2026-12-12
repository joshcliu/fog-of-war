"""Qualify a history-free private query for an opponent inside a sampled board."""
import json
import math
from pathlib import Path
import sys
import time
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
import numpy as np
from benchmarks.belief_value.data import save, sha
from benchmarks.compute_slot import compute_slot
from benchmarks.opponent_portfolio.frozen_model_fidelity import MANIFEST, MODEL, OUTPUT, read_game
from benchmarks.opponent_portfolio.rollout_opponent import RolloutOpponent
from benchmarks.public_policy.private_stream import export_actor


def main():
    source=json.loads(OUTPUT.read_text())
    assert source['modelSha256']==sha(MODEL)
    model=RolloutOpponent(MODEL)
    rows={r['id']:r for r in json.loads(MANIFEST.read_text())['games']}
    turns=hits=top3=0
    loss=0.
    durations=[]
    for entry in source['games']:
        g=read_game(rows[entry['game']])
        for seat in ('white','black'):
            for r in export_actor(g,seat,stop_ply=79):
                f=r['features']
                if f['ply']<36:
                    continue
                start=time.perf_counter()
                p=model.probabilities(f['view'],f['legal'],seat=='white',f['ply'])
                durations.append(time.perf_counter()-start)
                assert set(p)==set(f['legal']) and abs(1.-sum(p.values()))<1e-5
                assert all(0<x<=1 for x in p.values())
                ranking=sorted(p,key=lambda m:(-p[m],m))
                hits+=int(ranking[0]==r['target'])
                top3+=int(r['target'] in ranking[:3])
                loss-=math.log(p[r['target']])
                turns+=1
    assert turns==source['totals']['turns']
    out=dict(inputSha256=sha(OUTPUT),modelSha256=sha(MODEL),adapterSha256=sha(ROOT/'benchmarks/opponent_portfolio/rollout_opponent.py'),
             turns=turns,top1=hits,top3=top3,meanLogLoss=loss/turns,
             localMacQueryP95ms=1000*float(np.percentile(durations,95)),
             scope='Feasibility only. Uses the same families as the full private information comparison.')
    save(ROOT/'results/opponent-portfolio-rollout-adapter-2026-11-14.json',out)
    print(out)


if __name__=='__main__':
    with compute_slot('qualify the history-free private opponent rollout query'):
        main()

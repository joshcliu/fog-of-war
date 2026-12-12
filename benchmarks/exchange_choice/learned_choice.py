"""Use the trained reply policy and private values to compare the two sealed actions."""
from collections import Counter
from math import floor
from pathlib import Path
import json
import random
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
import chess
import numpy as np
from referee import FowBoard, observation, fow_moves
from uniform_random import ObservationTracker
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha
from research.full_menu_player import Player,private_view,move_features


def terminal(b,side):
    king=b.king(not b.turn)
    if king is None or b.is_attacked_by(b.turn,king):return float(b.turn==side)
    if b.halfmove_clock>=100 or not fow_moves(b):return .5
    return None


def sample_responses(board,prior,player,draws,ply,cache):
    turn=board.turn
    view=observation(board,turn)
    rights=int(board.castling_rights & board.occupied_co[turn])
    key=(prior,view,rights)
    if key not in cache:
        tracker=ObservationTracker(turn,rights=rights)
        tracker.observe(prior);tracker.observe(view)
        menu=sorted(tracker.legal_moves(),key=lambda m:m.uci())
        assert menu
        tokens=private_view(view,turn)
        state=player.states(tokens,np.zeros_like(tokens),True,ply)[0]
        flip=0 if turn else 56
        features=move_features(tokens,np.array([m.from_square^flip for m in menu]),
            np.array([m.to_square^flip for m in menu]),np.array([(m.promotion or 1)-1 for m in menu]))
        scores=player.policy(state,features).astype(float)
        total=np.cumsum(np.exp(scores-scores.max()))
        cache[key]=menu,[menu[int(np.searchsorted(total,q*total[-1],side='right'))] for q in draws]
    menu,picks=cache[key]
    assert set(fow_moves(board))==set(menu)
    return picks


def estimate(roots,actions,ply,draws,player):
    focal=ply%2==0
    cache={};features=[];events=[];totals=np.zeros(2);mass=np.zeros(2,dtype=int)
    for fen,weight in Counter(roots).items():
        b=FowBoard(fen)
        prior=observation(b,not focal)
        for i,name in enumerate(actions):
            b.push_uci(name)
            end=terminal(b,focal)
            if end is not None:
                totals[i]+=end*weight*len(draws);mass[i]+=weight*len(draws)
            else:
                replies=sample_responses(b,prior,player,draws,ply+1,cache)
                for reply,n in Counter(replies).items():
                    b.push(reply)
                    w=n*weight;end=terminal(b,focal);mass[i]+=w
                    if end is not None:totals[i]+=w*end
                    else:
                        for seat in (focal,not focal):
                            features.append(private_view(observation(b,seat),seat))
                            events.append((i,w,seat==focal))
                    b.pop()
            b.pop()
    if features:
        obs=np.array(features)
        turn=np.array([same for _,_,same in events])
        values=player.values(player.states(obs,np.zeros_like(obs),turn,ply+2))
        for v,(i,w,same) in zip(values,events,strict=True):
            totals[i]+=w*(1+(float(v) if same else -float(v)))/4
    assert list(mass)==[len(roots)*len(draws)]*2
    return (totals/mass).tolist()


def main():
    file=ROOT/'benchmarks/exchange_choice/learned_choice_design.json';p=read(file)
    assert read(ROOT/p['gateReceipt'])['qualified']
    plan=read(ROOT/p['branchProtocol']);player=Player(ROOT/p['model']);rows=[]
    out=ROOT/'results'/p['id'];out.mkdir()
    for key,c in plan['cases'].items():
        if c['index']==p['excludedOrigin']:continue
        trace=ROOT/c['sourceFolder']/'opponent.jsonl'
        assert sha(trace)==plan['remoteHashes'][str(trace.relative_to(ROOT))]
        record=next(r for r in map(json.loads,trace.read_text().splitlines()) if r['ply']==c['ply'])
        start=time.perf_counter()
        offset=random.Random(p['seed']+int(key)).random()
        draws=[(i+offset)/p['samples'] for i in range(p['samples'])]
        values=estimate(record['roots'],c['actions'],c['ply'],draws,player)
        elapsed=time.perf_counter()-start
        assert all(0<=v<=1 for v in values)
        rows.append(dict(index=c['index'],origin=c['originSeed'],actions=c['actions'],ply=c['ply'],
            values=values,rootCount=len(record['roots']),elapsed=elapsed,timely=elapsed<=p['seconds'],
            selected=int(elapsed<=p['seconds'] and values[1]-values[0]>p['threshold'])))
    assert len({r['origin'] for r in rows})==31
    result=dict(designSha256=sha(file),modelSha256=sha(ROOT/p['model']),branchSha256=sha(ROOT/p['branchProtocol']),
       runnerSha256=sha(Path(__file__)),cases=rows,switched=sum(r['selected'] for r in rows),
       timely=sum(r['timely'] for r in rows),strengthGames=0)
    result['decisionGatePassed']=result['switched']>=4
    save(out/'choices.json',result)
    print({k:v for k,v in result.items() if k!='cases'})

if __name__=='__main__':
    with compute_slot('seal prospective learned exchange choices'):main()

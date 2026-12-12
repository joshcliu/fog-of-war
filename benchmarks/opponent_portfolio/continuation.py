"""Resume the referee from the actual prefix, and give each player only its own transcript."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter'),str(ROOT/'agent')]
import chess
from referee import FowBoard, fow_moves, observation, outcome, position_key
from uniform_random import ObservationTracker
from policy import Agent
from benchmarks.continuation_value.worker_v3 import Actor
from benchmarks.opponent_portfolio.policy import pursue


def digest(x):
    return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def restore(plan,case):
    base=ROOT/plan['corpus']/f"game-{case['parent']:04d}"
    ref=json.loads((base/'referee.json').read_text())
    records={}
    for side in ('white','black'):
        p=json.loads((base/(side+'-private.json')).read_text())
        records[side]=dict(observations=p['observations'][:case['ply']+1],
                           ownMoves={k:v for k,v in p['ownMoves'].items() if int(k)<case['ply']})
    b=FowBoard()
    reps=Counter({position_key(b):1})
    for n,frame in enumerate(ref['frames'][:case['ply']+1]):
        assert n==frame['ply'] and frame['fen']==b.fen(en_passant='fen') and outcome(b,reps) is None
        for s in records:
            assert observation(b,s=='white')==frame[s]==records[s]['observations'][n]
        if n<case['ply']:
            key='white' if b.turn else 'black'
            uci=ref['moves'][n]
            assert uci==records[key]['ownMoves'][str(n)] and chess.Move.from_uci(uci) in fow_moves(b)
            b.push_uci(uci)
            reps[position_key(b)]+=1
    assert (case['side']=='white')==b.turn
    return b,reps,list(frame['clocks']),records


class PrivateOpponent:
    def __init__(self,name,side,seed):
        self.side=side
        self.agent=Agent(side,seed=seed,mode='visible') if name=='historical' else None
        self.tracker=self.agent.tracker if self.agent else ObservationTracker(side)

    def observe(self,view):
        if self.agent:
            self.agent.observe(view)
        else:
            self.tracker.observe(view)

    def record(self,move):
        if self.agent:
            self.agent.record_move(move)
        else:
            self.tracker.record_move(move)

    def choose(self):
        legal=sorted(m.uci() for m in self.tracker.legal_moves())
        move=self.agent.choose().uci() if self.agent else pursue(self.tracker.current,self.side,legal)
        return move,legal


def collect(plan,case,job,folder,slots):
    b,reps,clocks,records=restore(plan,case)
    own=b.turn
    native={}
    receipt={}
    other=None
    log=[]
    try:
        for seat in (True,False):
            name='white' if seat else 'black'
            inputs=records[name]
            if seat==own or job['opponent']=='release':
                cfg=dict(python=plan['nativePython'],payload=plan['payload'])
                actor=Actor(cfg,name,job['seed']+int(not seat),folder/name,slots)
                native[seat]=actor
                state=actor.call(dict(op='restore',seconds=120.,**inputs),125.)
                assert state['complete'] and state['transcriptSha256']==digest(inputs)
                assert state['observation']==observation(b,seat) and state['ply']==state['endpoint']==case['ply']
                receipt[name]=dict(history=digest(inputs),updates=digest(state['updates']),worlds=state['worlds'])
            else:
                other=PrivateOpponent(job['opponent'],seat,job['seed']+int(not seat))
                for k,text in enumerate(inputs['observations']):
                    other.observe(text)
                    if str(k) in inputs['ownMoves']:
                        other.record(chess.Move.from_uci(inputs['ownMoves'][str(k)]))
        if any(x['worlds']==0 for x in receipt.values()):
            return dict(status='empty restored belief',receipt=receipt,log=log)
        while True:
            terminal=outcome(b,reps)
            if terminal:
                return dict(status='complete',result=terminal[0],reason=terminal[1],log=log,clocks=clocks,receipt=receipt)
            if len(log)>=plan['maxSuffixPlies']:
                return dict(status='censored',log=log,clocks=clocks,receipt=receipt)
            if log:
                for seat,actor in native.items():
                    actor.call(dict(op='observe',observation=observation(b,seat)))
                if other:
                    other.observe(observation(b,not own))
            seat=b.turn
            i=int(not seat)
            start=time.monotonic()
            if not log:
                uci=case['actions'][job['action']]
                response=native[seat].call(dict(op='force',move=uci))
                assert response['forced']==uci and response['ply']==case['ply']
                elapsed=case['rootSeconds']
                source='forced'
            elif seat in native:
                reply=native[seat].call(dict(op='play',clock=clocks[i],increment=2.,iterations=None),
                                        min(8.,clocks[i]+.35))
                elapsed=time.monotonic()-start
                row=reply['row']
                assert elapsed<=row['budgetSeconds']+.35 and not str(row['error'] or '').startswith('search integrity:')
                assert reply['observation']==observation(b,seat) and reply['ply']==len(b.move_stack)
                assert sorted(reply['legal'])==sorted(m.uci() for m in fow_moves(b))
                uci,source=reply['move'],row['source']
            else:
                uci,legal=other.choose()
                assert legal==sorted(m.uci() for m in fow_moves(b))
                other.record(chess.Move.from_uci(uci))
                elapsed=time.monotonic()-start
                source=job['opponent']
            assert 0<=elapsed<clocks[i] and chess.Move.from_uci(uci) in fow_moves(b)
            clocks[i]+=2.-elapsed
            log.append(dict(move=uci,source=source,elapsed=elapsed))
            b.push_uci(uci)
            reps[position_key(b)]+=1
    finally:
        for actor in native.values():
            actor.close()
        with (folder/'partial.json').open('x') as f:
            json.dump(log,f)

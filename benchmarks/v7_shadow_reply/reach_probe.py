"""From natural starts, distinguish the effects of our surprise and the rival's surprise."""
from collections import Counter
from contextlib import ExitStack
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import json
import os
import random
import sys
import time

from benchmarks.v7_alias_attack.local_check import ROOT, Worker, compute_slot, digest, referee, scorer_env, wire, write


def branch(p, spec, deviate, env):
    board=referee.FowBoard()
    counts=Counter({referee.position_key(board):1})
    previous=['-','-']; pending=[[],[]]; receipts=[]; effective=None
    with ExitStack() as scope, patch.dict(os.environ,env):
        workers=[]
        for side in (0,1):
            args=SimpleNamespace(brain=str(ROOT/p['reader']),seed=spec['seed']+side*1000000,
                                 engine=str(ROOT/p['engine']),rounds=4)
            w=Worker(args,'candidate','wb'[side]);workers.append(w);scope.callback(w.close)
        for ply in range(spec['ply']+3):
            terminal=referee.outcome(board,counts)
            if terminal:
                return dict(turns=receipts,chosen=effective,end=list(terminal))
            side=ply%2
            for idx in (0,1):pending[idx].append(referee.observation(board,idx==0))
            end=time.monotonic()+180.
            workers[side].send(wire(ply//2+1,previous[side],'-',180.,end,pending[side]))
            pending[side].clear()
            row=workers[side].read(end+5)
            if not row or row.get('choice','-')=='-':
                return dict(turns=receipts,chosen=effective,end=['abstention','primary unavailable'])
            legal={m.uci():m for m in referee.fow_moves(board)}
            native=row['choice']
            assert native in legal and row['seq']==ply//2+1
            move=native
            alternatives=sorted(k for k in legal if k!=native and row.get('strategy',{}).get(k,0.)==0.)
            if ply==spec['ply'] and alternatives:
                effective=random.Random(spec['alternativeSeed']).choice(alternatives)
                if deviate:move=effective
            receipts.append(dict(ply=ply,side=side,native=native,played=move,unsupported=row.get('menuUnsupported',False),
                mass=row.get('menuLinkedMass'),worlds=row.get('rootWorlds'),belief=row.get('positions'),
                linked=row.get('menuLinkedRoots'),historyRoots=row.get('menuHistoryRoots'),playedPolicy=row.get('strategy',{})))
            previous[side]=move;board.push(legal[move]);counts[referee.position_key(board)]+=1
    return dict(turns=receipts,chosen=effective,end=None)


def run(p):
    assert all(digest(ROOT/f)==h for f,h in p['pins'].items())
    env=scorer_env(ROOT,sys.executable)|{'FOW_PRIOR_MODEL':str(ROOT/p['model']),
        'FOGITOS_TARGET_ACTOR':'1','OPENBLAS_NUM_THREADS':'1','OMP_NUM_THREADS':'1'}
    out=ROOT/p['output'];out.mkdir(exist_ok=False)
    stats=Counter();rows=[]
    for i,spec in enumerate(p['origins']):
        order=['ordinary','surprise']; random.Random(spec['alternativeSeed']+1).shuffle(order)
        branches={arm:branch(p,spec,arm=='surprise',env) for arm in order}
        x,y=branches['ordinary'],branches['surprise'];cut=spec['ply']
        assert x['turns'][:cut]==y['turns'][:cut] and x['chosen']==y['chosen']
        if len(x['turns'])>cut:
            a=x['turns'][cut].copy();b=y['turns'][cut].copy();a.pop('played');b.pop('played');assert a==b
        for offset,role in ((1,'defender'),(2,'deviator')):
            if not x['chosen'] or any(len(z['turns'])<=cut+offset for z in (x,y)):continue
            a,b=(z['turns'][cut+offset] for z in (x,y))
            assert a['mass'] is not None and b['mass'] is not None
            stats[role+'Pairs']+=1
            stats[role+'OrdinaryZero']+=int(a['unsupported'])
            stats[role+'SurpriseZero']+=int(b['unsupported'])
            stats[role+'NewZero']+=int(b['unsupported'] and not a['unsupported'])
            stats[role+'RemovedZero']+=int(a['unsupported'] and not b['unsupported'])
        rows.append(dict(spec=spec,branches=branches))
        write(out/f'origin-{i}.json',rows[-1])
    write(out/'result.json',dict(scheduled=len(rows),counts=stats,
       advances=stats['defenderPairs']>=24 and stats['defenderNewZero']-stats['defenderRemovedZero']>=4))


if __name__=='__main__':
    p=json.loads(Path(sys.argv[1]).read_bytes())
    with compute_slot(p['id']):run(p)

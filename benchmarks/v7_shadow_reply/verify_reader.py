"""Check fixed-work noninterference on the archived failing history under unused seeds."""
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import os
import sys
import time

from benchmarks.v7_alias_attack.local_check import ROOT, Worker, private_turns, scorer_env, wire
from benchmarks.v7_shadow_reply.study import frames


def verify(plan):
    case=plan['engineeringFixture']
    data=frames(case['source'])
    env=scorer_env(ROOT,sys.executable) | {'FOW_PRIOR_MODEL':str(ROOT/plan['model']),
              'OPENBLAS_NUM_THREADS':'1','OMP_NUM_THREADS':'1','FOGITOS_TARGET_ACTOR':'1'}
    receipts=[]
    for seed in plan['verificationSeeds']:
        records=[]
        for binary in (plan['brain'],plan['reader']):
            args=SimpleNamespace(brain=str(ROOT/binary),engine=str(ROOT/plan['engine']),seed=seed,rounds=4)
            with patch.dict(os.environ,env), closing(Worker(args,'candidate',case['seat'][0])) as worker:
                states=[]
                for n,(_,own,views,bank) in enumerate(private_turns(data,case['seat'],plan['fixtureOwnMoves']),1):
                    end=time.monotonic()+bank
                    worker.send(wire(n,own,'-',bank,end,views))
                    row=worker.read(end+5)
                    assert row and row['seq']==n
                    states.append(row)
                records.append(states)
        assert len(records[0])==len(records[1])>0
        for a,b in zip(*records, strict=True):
            for key in ('choice','rootWorlds','positions','strategy','iterations','expansions'):
                assert a.get(key)==b.get(key),(key,seed,a['seq'])
            if b.get('menuUnsupported'):
                assert b['menuLinkedMass']==0 and 'targetMenu' not in b
            elif 'targetMenu' in b:
                assert b['menuLinkedMass']>0 and b['choice'] in b['targetMenu']
        receipts.append(dict(seed=seed,turns=len(records[0]),unsupported=[
            {k:r[k] for k in ('seq','choice','positions','rootWorlds','menuLinkedMass','menuHistoryRoots','menuLinkedRoots')}
            for r in records[1] if r.get('menuUnsupported')]))
    return receipts

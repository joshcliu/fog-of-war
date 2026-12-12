"""Paired fixed-work private replay measurements, independent of game outcomes."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import subprocess
import time
from benchmarks.v5_deadline_reserve.player import wire
from benchmarks.v8_policy_alternatives.build import ARMS,ROOT
import json


def flags(arm):
    if arm not in ARMS: raise ValueError(arm)
    env={'FOGITOS_EXACT_BELIEF':'1','FOW_TACTICAL32':'tactical','FOW_STREAMED_SEARCH':'0'}
    if arm in ('initial','both'):env['FOGITOS_PRIVATE_INITIAL']='1'
    if arm in ('settled','both'):env['FOGITOS_AVERAGE_SETTLED']='1'
    return env


def probe(plan,out,engine,python):
    def replay(case):
        result={}
        for arm in ARMS:
            env={k:v for k,v in os.environ.items() if not k.startswith(('FOGITOS_','FOW_'))}
            env.update(flags(arm),FOW_PRIOR_SCRIPT=str(ROOT/'benchmarks/v6_tactical_sampler/server.py'),
                       FOW_PRIOR_MODEL=str(ROOT/plan['frozenExperiment']/'model'),FOW_PRIOR_PYTHON=str(python),
                       OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1')
            args=[out/'brain','candidate',case['side'][0],str(case['seed']),engine,'48']
            packets=b''.join(wire(i,'-',t['forced'],t['bank'],time.monotonic()+90,t['views'])
                              for i,t in enumerate(case['turns'],1))
            proc=subprocess.run(args,input=packets,capture_output=True,env=env,check=True,timeout=95)
            lines=proc.stdout.splitlines()
            assert lines[0]==b'READY' and len(lines)==len(case['turns'])+1
            trace=[json.loads(line) for line in lines[1:]]
            assert all(t['choice']==a['forced'] for t,a in zip(trace[:-1],case['turns'][:-1]))
            r=trace[-1]
            assert r['choice'] in case['legal'] and r['combinedBelief'] and r['tacticalEnabled']
            assert not any(t.get('samplerExpired') for t in trace)
            assert r['iterations']==58 and ('splitInitializations' in r)==(arm in ('initial','both'))
            if arm in ('settled','both'):assert r['settledPasses']==10
            result[arm]={k:r[k] for k in ('choice','positions','iterations','splitInitializations','settledChanged',
                                           'lastOnlyMove','rootWorlds','expansions') if k in r}
        assert len({r['positions'] for r in result.values()})==1
        return dict(id=case['game'],side=case['side'],ply=case['ply'],arms=result)
    with ThreadPoolExecutor(max_workers=2) as pool:
        cases=list(pool.map(replay,plan['diagnosticCases']))
    measures={}
    for arm in ARMS[1:]:
        changed=sum(c['arms'][arm]['choice']!=c['arms']['filter']['choice'] for c in cases)
        split=sum(c['arms'][arm].get('splitInitializations',0)>0 for c in cases)
        within=sum(c['arms'][arm].get('settledChanged',False) for c in cases)
        measures[arm]=dict(changedDecisions=changed,splitDecisions=split,sameTreeSwitches=within)
    eligibility={'initial':measures['initial']['changedDecisions']>=2 and measures['initial']['splitDecisions']>=2,
                 'settled':measures['settled']['sameTreeSwitches']>=2}
    eligibility['both']=eligibility['initial'] and eligibility['settled']
    return dict(cases=cases,measures=measures,eligible=eligibility)

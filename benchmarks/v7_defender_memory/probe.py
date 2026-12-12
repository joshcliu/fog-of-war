"""Exercise actual private prefixes and compare defense advice on identical weighted rows."""
import json
import os
import subprocess
import time
from benchmarks.v5_deadline_reserve.player import wire
from benchmarks.v7_defender_memory.build import ROOT

COMMON=('FOGITOS_EXACT_BELIEF','FOGITOS_PRICE_SIGHTING','FOGITOS_SIGHTING_MATCHED_DEPTH','FOGITOS_TWO_SECOND_SEARCH')
ARMS=('ordinary','memory','depth','both')


def flags(arm):
    active=list(COMMON)
    if arm in ('memory','both'):
        active.append('FOGITOS_SIGHT_MEMORY')
    if arm in ('depth','both'):
        active.append('FOGITOS_SIGHT_REPLY')
    return {k:'1' for k in active}


def probe(out,plan,engine,python):
    data=[]
    for case in plan['diagnosticCases']:
        # Both interventions can be observed on precisely the same panel in one process.
        env=dict(os.environ,**flags('both'),FOGITOS_MEMORY_AUDIT='1',FOW_TACTICAL32='tactical',
                 FOW_PRIOR_SCRIPT=str(ROOT/'benchmarks/v6_tactical_sampler/server.py'),
                 FOW_PRIOR_MODEL=str(ROOT/plan['frozenExperiment']/'model'),FOW_PRIOR_PYTHON=str(python),
                 OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1')
        with subprocess.Popen([out/'brain','candidate',case['side'][0],str(case['seed']),engine,'0'],
                              env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
            assert proc.stdout.readline().strip()==b'READY'
            for i,turn in enumerate(case['turns'],1):
                proc.stdin.write(wire(i,'-',turn['forced'],turn['bank'],time.monotonic()+turn['bank']-.5,turn['views']))
                proc.stdin.flush()
                r=json.loads(proc.stdout.readline())
                if turn['forced']!='-':
                    assert r['choice']==turn['forced']
            proc.stdin.close()
            assert proc.wait(timeout=15)==0
        assert r['choice'] in case['legal'] and r['combinedBelief'] and r['defenderMemory'] and r['defenderDepth']
        assert 0<=r['memoryExtensions']<=r['sightPairs']<=12
        assert 0<=r['newReplyPairs']<=r['completeReplyPairs']
        data.append(dict(game=case['game'],ply=case['ply'],side=case['side'],
                         **{k:r[k] for k in ('choice','sightPairs','memoryExtensions','multipleMemories',
                                'memoryReplyChanges','memoryPriceChanges','completeReplyPairs','newReplyPairs',
                                'alternativeReplyPairs','memorySeconds','memoryTimedOut')}))
    memory=sum(r['memoryExtensions']>0 for r in data)
    depth=sum(r['newReplyPairs']>0 for r in data)
    advice=sum(r['memoryReplyChanges']>0 or r['memoryPriceChanges']>0 for r in data)
    return dict(cases=data,extendedDecisions=memory,changedAdviceOrPriceDecisions=advice,newDepthDecisions=depth,
                memoryPassed=memory>=2 and advice>=1,depthPassed=depth>=2)

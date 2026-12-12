"""Replay only the current player's own observations and moves in the release worker."""
import json
import os
from pathlib import Path
import runpy
import sys
import time
from types import SimpleNamespace

pkg, private, scenario, arm = sys.argv[1:]
pkg=Path(pkg).resolve()
case=json.loads(Path(private).read_text())
os.chdir(pkg)
sys.path.insert(0,str(pkg))
import player

os.environ.update(runpy.run_path(str(pkg/'launch.py'))['DEFAULTS'])
os.environ.update(FOW_STREAMED_SEARCH='0',FOW_TACTICAL32='tactical',FOW_PRIOR_PYTHON=sys.executable,
                  FOW_PRIOR_SCRIPT=str(pkg/'benchmarks/v6_tactical_sampler/server.py'),FOW_PRIOR_MODEL=str(pkg/'model'),
                  FOW_BELIEF_THREADS='1',FOW_ENGINE_SECONDS='30',FOW_SEARCH_CAP_EARLY='3.5',FOW_SEARCH_EARLY_TURNS='10',
                  FOW_SEARCH_CAP='6',FOW_CLOCK_SHARE='12',FOW_CLOCK_RESERVE='30',
                  OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',OMP_NUM_THREADS='1')
if arm=='affordable':
    os.environ['FOW_AFFORDABLE_T2']='1'
if not runpy.run_path(str(pkg/'thp_policy.py'))['configure'](allow_unsupported=False)['disabled']:
    raise ValueError('THP policy failed')
worker=player.Worker(SimpleNamespace(brain=str(pkg/'bin/brain'),engine=str(pkg/'bin/stockfish14'),
    seed=198134+case['pair'],rounds=0),'candidate',case['color'][0])
rows=[]
fixture=scenario=='feedback'
try:
    turns=case['turns'][:2] if fixture else case['turns']
    last='-'
    for i,entry in enumerate(turns,1):
        live=fixture or i==len(turns)
        bank=(30. if i==1 else 15.) if fixture else (float(scenario) if live else entry['bank'])
        end=time.monotonic()+(bank-min(2.,bank*.25) if live else 90.)
        wire=player.wire(i,last,('-' if live else entry['own']),bank,end,entry['views'])
        worker.send(wire); row=worker.read(end)
        if not row or row['seq']!=i or row['empty'] or row['engineFailures'] or row['beliefWeightedFailures']:
            raise ValueError(('Search or belief failure',case['pair'],i,row))
        if not live and row['choice']!=entry['own']:raise ValueError(('Mismatch',i))
        if live:
            last=entry['own']
            keys=('choice','positions','iterations','rootWorlds','pmax','beliefSeconds','constructionSeconds','searchSeconds',
                  'ordinaryRefinement','affordableRefinement','affordablePriorResidual','affordablePriorCount','strategy')
            rows.append({k:row.get(k) for k in keys})
    if fixture:
        expected=max(0.,30.+2.-15.-rows[0]['beliefSeconds']-rows[0]['searchSeconds'])
        if rows[1]['affordablePriorCount']!=1 or abs(rows[1]['affordablePriorResidual']-expected)>1e-4 or expected<=1:
            raise ValueError(('Private residual feedback incorrect',expected,rows))
    elif arm=='affordable' and (rows[-1]['affordablePriorCount']!=0 or rows[-1]['affordablePriorResidual']!=0):
        raise ValueError('Forced moves entered residual memory')
    print(json.dumps(dict(rows=rows)))
finally:
    worker.close()

"""Run the frozen release worker on recorded private observations and real banks."""
import json
import os
from pathlib import Path
import runpy
import sys
import time
from types import SimpleNamespace

pkg,case=(Path(x).resolve() for x in sys.argv[1:])
c=json.loads(case.read_text())
sys.path.insert(0,str(pkg))
os.chdir(pkg)
import player

thp=runpy.run_path(str(pkg/'thp_policy.py'))['configure'](allow_unsupported=False)
if not thp['disabled']:raise ValueError('Production memory policy unavailable')
defaults=runpy.run_path(str(pkg/'launch.py'))['DEFAULTS']
if defaults['FOW_BELIEF_THREADS']!='3' or defaults['FOW_ENGINE_TOP']!='2000':
    raise ValueError('Unexpected production belief settings')
os.environ.update(defaults)
os.environ.update(FOW_STREAMED_SEARCH='0',FOW_TACTICAL32='tactical',FOW_PRIOR_PYTHON=sys.executable,
                  FOW_PRIOR_SCRIPT=str(pkg/'benchmarks/v6_tactical_sampler/server.py'),FOW_PRIOR_MODEL=str(pkg/'model'),
                  OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1')
worker=player.Worker(SimpleNamespace(brain=str(pkg/'bin/brain'),engine=str(pkg/'bin/stockfish14'),
                                     seed=c['probeSeed'],rounds=4),'candidate',c['color'][0])
try:
    for seq,t in enumerate(c['turns'],1):
        expiry=time.monotonic()+90
        worker.send(player.wire(seq,'-',t['own'],t['bank'],expiry,t['observations']))
        row=worker.read(expiry)
        if not row or row['choice']!=t['own'] or row['seq']!=seq or row['empty']:
            raise ValueError(('Private replay failed',case.name,seq,row))
        print(json.dumps(dict(turn=seq,**{k:row[k] for k in ('choice','positions','beliefSeconds','beliefTrims',
            'beliefCapacity','engineBoardsAll','engineSeconds','engineFailures','beliefRepairs','beliefWeightedFailures','empty')})),flush=True)
finally:
    worker.close()

"""Compare the release worker on fixed private histories for White and Black."""
import json
import os
from pathlib import Path
import runpy
import sys
import time
from types import SimpleNamespace

pkg, cases = (Path(x).resolve() for x in sys.argv[1:])
sys.path.insert(0, str(pkg))
os.chdir(pkg)
import player

os.environ.update(runpy.run_path(str(pkg/'launch.py'))['DEFAULTS'])
os.environ.update(FOW_STREAMED_SEARCH='0', FOW_TACTICAL32='tactical',
                  FOW_PRIOR_PYTHON=sys.executable, FOW_BELIEF_THREADS='1',
                  FOW_PRIOR_SCRIPT=str(pkg/'benchmarks/v6_tactical_sampler/server.py'),
                  FOW_PRIOR_MODEL=str(pkg/'model'), FOW_ENGINE_SECONDS='30',
                  OPENBLAS_NUM_THREADS='1', OMP_NUM_THREADS='1', MKL_NUM_THREADS='1')
rows = {}
for color in ('white', 'black'):
    worker = player.Worker(SimpleNamespace(brain=str(pkg/'bin/brain'), engine=str(pkg/'bin/stockfish14'),
                            seed=197413, rounds=4), 'candidate', color[0])
    turns = []
    views = []
    last = '-'
    try:
        for event in (cases / f'A3-024-{color}.txt').read_text().splitlines():
            if event.startswith('O '):
                views.append(event[2:])
                continue
            end = time.monotonic() + 60
            worker.send(player.wire(len(turns)+1, last, '-', 180, end, views))
            result = worker.read(end)
            if not result or result['choice'] == '-':
                raise ValueError((color, result))
            turns.append({k:result[k] for k in ('choice','positions','iterations','expansions','strategy')})
            views = []
            last = event[2:]
            if len(turns) == 3:
                break
    finally:
        worker.close()
    if len(turns) != 3:
        raise ValueError(color)
    rows[color] = turns
print(json.dumps(rows, sort_keys=True))

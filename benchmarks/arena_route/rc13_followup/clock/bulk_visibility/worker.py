"""Drive one real timed search from this player's observations and preceding own actions."""
import gzip
import json
import os
from pathlib import Path
import runpy
import sys
import time
from types import SimpleNamespace

HERE=Path(__file__).resolve().parent


def play(pkg,case):
    sys.path.insert(0,str(pkg))
    os.chdir(pkg)
    import player
    os.environ.update(runpy.run_path(str(pkg/'launch.py'))['DEFAULTS'])
    os.environ.update(FOW_STREAMED_SEARCH='0',FOW_TACTICAL32='tactical',FOW_PRIOR_PYTHON=sys.executable,
                      FOW_PRIOR_SCRIPT=str(pkg/'benchmarks/v6_tactical_sampler/server.py'), FOW_PRIOR_MODEL=str(pkg/'model'),
                      OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1')
    if not runpy.run_path(str(pkg/'thp_policy.py'))['configure'](allow_unsupported=False)['disabled']:
        raise ValueError('Memory policy failed')
    worker=player.Worker(SimpleNamespace(brain=str(pkg/'bin/brain'),engine=str(pkg/'bin/stockfish14'),
                                         seed=case['seed'],rounds=0),'candidate',case['color'][0])
    rows=[]
    try:
        for seq,turn in enumerate(case['turns'],1):
            start=time.monotonic()
            end=start+turn['bank']-min(2.,turn['bank']*.25)
            worker.send(player.wire(seq,'-',turn['forced'],turn['bank'],end,turn['views']))
            row=worker.read(end)
            elapsed=time.monotonic()-start
            if not row or row.get('seq')!=seq or (turn['forced']!='-' and row['choice']!=turn['forced']):
                raise RuntimeError(('Private transcript failed',case['id'],seq))
            if row['engineFailures'] or row['beliefWeightedFailures']:
                raise RuntimeError(('Worker failure',case['id'],seq))
            rows.append(dict(row, elapsed=elapsed))
        return rows
    finally:
        worker.close()


if __name__=='__main__':
    cases=json.loads(gzip.decompress((HERE/'private.json.gz').read_bytes()))
    case=next(c for c in cases if c['id']==sys.argv[2])
    print(json.dumps(play(Path(sys.argv[1]).resolve(),case), allow_nan=False))

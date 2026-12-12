"""Replay a single player's private history and read the frozen search twice in fixtures."""
import json
import os
from pathlib import Path
import runpy
import sys
import time
from types import SimpleNamespace

HERE=Path(__file__).resolve().parent


def predict(pkg,case,fixture):
    if not case['turns']:return dict(id=case['id'],status='short')
    pkg=pkg.resolve()
    sys.path.insert(0,str(pkg))
    os.chdir(pkg)
    import player
    cfg=runpy.run_path(str(pkg/'launch.py'))['DEFAULTS']
    os.environ.update(cfg,FOW_STREAMED_SEARCH='0',FOW_TACTICAL32='tactical',FOW_PRIOR_PYTHON=sys.executable,
        FOW_PRIOR_MODEL=str(pkg/'model'),FOW_PRIOR_SCRIPT=str(pkg/'benchmarks/v6_tactical_sampler/server.py'),
        FOW_LIKELIHOOD_FIXED_DEPTH='0',OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1')
    if sys.platform.startswith('linux'):
        policy=runpy.run_path(str(pkg/'thp_policy.py'))['configure'](allow_unsupported=False)
        if not policy['disabled']:raise ValueError('Linux memory policy failed')
    args=SimpleNamespace(brain=str(HERE/'lab-brain'),engine=str(pkg/'bin/stockfish14'),seed=case['seed'],rounds=4 if fixture else 0)
    worker=player.Worker(args,'candidate',case['color'][0])
    try:
        turns=case['turns'][:1] if fixture else case['turns']
        for seq,t in enumerate(turns,1):
            last=seq==len(turns)
            end=time.monotonic()+t['bank']-min(2.,.25*t['bank'])
            worker.send(player.wire(seq,'-', '-' if last else t['action'],t['bank'],end,t['views']))
            row=worker.read(end+.1)
            if (not row or row.get('seq')!=seq or time.monotonic()>end+.1 or row['engineFailures'] or row['beliefWeightedFailures']
                or (not last and row['choice']!=t['action'])):raise RuntimeError(('Invalid worker response',case['id'],seq,row and row['choice']))
        if row.get('empty') or row['choice']=='-':return dict(id=case['id'],status='empty belief')
        after=(case['turns'][1]['views'][0] if fixture else case['afterOwn'])
        query=('LIKELIHOOD '+t['action']+' '+after+'\n').encode()
        worker.send(query)
        prediction=worker.read(time.monotonic()+90)
        if prediction is None:raise RuntimeError('Missing readout')
        if fixture:
            worker.send(query)
            if prediction!=worker.read(time.monotonic()+90):raise ValueError('Readout mutated')
        if not prediction.get('paths'):return dict(id=case['id'],status='no covered roots')
        audit={k:row.get(k) for k in ('positions','rootWorlds','iterations','expansions','choice','beliefRepairs','searchSeconds')}
        return dict(id=case['id'],status='sealed',action=t['action'],afterOwn=after,search=audit,prediction=prediction)
    finally:
        worker.close()


if __name__=='__main__':
    case=json.loads(Path(sys.argv[2]).read_text())
    result=predict(Path(sys.argv[1]),case,len(sys.argv)>3)
    print(json.dumps(result,allow_nan=False))

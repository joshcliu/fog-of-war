"""Run one predeclared, fixed-work diagnostic on a leased Sketch5 lane."""
import gzip
import hashlib
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import time
from types import SimpleNamespace

from instrument import install

HERE = Path(__file__).resolve().parent
RUNS = HERE.parent
PARENT = RUNS.parent/'release/v11-rc12c'
CANDIDATE = HERE/'instrumented'
TRAINING_RUN = RUNS/'rc13-solver-pass-20261130-v1'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path, value):
    with path.open('x') as out:
        json.dump(value, out, indent=2)


def private_case(case):
    sys.path.insert(0, str(CANDIDATE))
    import player
    os.chdir(CANDIDATE)
    os.environ.update(runpy.run_path(str(CANDIDATE/'launch.py'))['DEFAULTS'])
    os.environ.update(FOW_STREAMED_SEARCH='0', FOW_TACTICAL32='tactical',
                      FOW_PRIOR_PYTHON=sys.executable,
                      FOW_PRIOR_SCRIPT=str(CANDIDATE/'benchmarks/v6_tactical_sampler/server.py'),
                      FOW_PRIOR_MODEL=str(CANDIDATE/'model'),
                      OMP_NUM_THREADS='1', MKL_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1')
    if not runpy.run_path(str(CANDIDATE/'thp_policy.py'))['configure'](allow_unsupported=False)['disabled']:
        raise ValueError('Huge-page policy unavailable')
    first = int(case['id'].split('-')[1])
    args = SimpleNamespace(brain=str(CANDIDATE/'bin/brain'), engine=str(CANDIDATE/'bin/stockfish14'),
                           seed=4121500001 + first, rounds=96)
    turns = []
    history = case['turns'][:12]
    worker = player.Worker(args, 'candidate', case['color'][0])
    try:
        for seq, turn in enumerate(history, 1):
            deadline = time.monotonic() + turn['bank'] - min(2., .25*turn['bank'])
            forced = turn['forced'] if seq < len(history) else '-'
            worker.send(player.wire(seq, '-', forced, turn['bank'], deadline, turn['views']))
            metrics = worker.read(deadline)
            if not metrics or metrics.get('seq') != seq:
                raise ValueError(('No reply', case['id'], seq))
            if forced != '-' and metrics.get('choice') != forced:
                raise ValueError(('Incorrect forced move', case['id'], seq))
            row = {k: v for k, v in metrics.items()
                   if 'Probe' in k or k in ('choice','positions','rootWorlds','iterations','expansions','empty')}
            row.update(seq=seq, forced=forced)
            turns.append(row)
    finally:
        worker.close()
    return dict(id=case['id'], turns=turns)


def main():
    protocol = json.loads((HERE/'protocol.json').read_text())
    if HERE.name != protocol['id'] or sha(PARENT.with_suffix('.zip')) != protocol['parentZipSha256']:
        raise ValueError('Run or parent identity mismatch')
    subprocess.run(['sha256sum','--quiet','-c','sources.sha256'],cwd=HERE,check=True)
    sys.path.insert(0, str(RUNS/'rc13-clock-validation-20261130-v1/capacity'))
    from capacity import available
    from field import PY, verify
    verify(PARENT, protocol['parentZipSha256'])
    slots = []
    while not slots:
        slots = available(1, [])
        if not slots:
            time.sleep(15)
    lane, handles = slots[0]
    os.sched_setaffinity(0, lane)
    shutil.copytree(PARENT,CANDIDATE,ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
    install(CANDIDATE/'native/search.hpp')
    def run(*args):
        return subprocess.check_output(['prlimit','--as=8589934592','--','timeout','10m',*map(str,args)],
                                       cwd=HERE, text=True)
    save(HERE/'start.json', dict(pid=os.getpid(),lane=lane))
    run('c++','-O3','-std=c++17','-pthread',CANDIDATE/'native/brain.cpp','-o',CANDIDATE/'bin/brain')
    source = RUNS/'rc13-castling-leaf-repair-20261130-v1'
    def parity(pkg):
        return json.loads(run(PY,'-B',source/'parity.py',pkg,source/'parity'))
    expected = parity(PARENT)
    if parity(CANDIDATE) != expected:
        raise ValueError('Fixed-work feature parity failed')
    save(HERE/'parity.json',expected)
    cases = json.loads(gzip.decompress((TRAINING_RUN/'cases.json.gz').read_bytes()))
    if len(cases) != 12:
        raise ValueError('Wrong private trajectory set')
    for case in cases:
        metrics = json.loads(run(PY,'-B',HERE/'probe.py',case['id']))
        save(HERE/(case['id']+'.json'), metrics)
    save(HERE/'completed.json',dict(cases=[r['id'] for r in cases],parent=protocol['parentZipSha256'],
                                    worker=sha(CANDIDATE/'bin/brain')))
    for h in handles:
        h.close()


if __name__ == '__main__':
    if len(sys.argv)>1:
        cases=json.loads(gzip.decompress((TRAINING_RUN/'cases.json.gz').read_bytes()))
        case=next(c for c in cases if c['id']==sys.argv[1])
        print(json.dumps(private_case(case)))
    else:
        main()

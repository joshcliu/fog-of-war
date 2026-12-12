"""Measure fixed-work CFR on private RC13 replay trees using one leased Linux lane."""
import gzip
import hashlib
import json
import os
from pathlib import Path
import random
import runpy
import shutil
import subprocess
import sys
import time
from types import SimpleNamespace

from install import install

HERE = Path(__file__).resolve().parent
PACKAGE_HASH = '2752116c4b4a05bdd596a901d40079320cb4a211aa52091cdb989429a6b3e9de'


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_new(path, value):
    with path.open('x') as out:
        json.dump(value, out, indent=2, allow_nan=False)


def play(case):
    pkg = HERE / 'candidate'
    sys.path.insert(0, str(pkg))
    os.chdir(pkg)
    import player
    env = runpy.run_path(str(pkg / 'launch.py'))['DEFAULTS']
    os.environ.update(env)
    os.environ.update(FOW_STREAMED_SEARCH='0', FOW_TACTICAL32='tactical',
                      FOW_PRIOR_PYTHON=sys.executable,
                      FOW_PRIOR_SCRIPT=str(pkg / 'benchmarks/v6_tactical_sampler/server.py'),
                      FOW_PRIOR_MODEL=str(pkg / 'model'), FOW_FUSED_ROOT_VALUES='0',
                      OMP_NUM_THREADS='1', MKL_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1')
    if not runpy.run_path(str(pkg / 'thp_policy.py'))['configure'](allow_unsupported=False)['disabled']:
        raise RuntimeError('Huge-page policy failed')
    result = dict(id=case['id'], target=case['target'], color=case['color'], measurements=[])
    worker = player.Worker(SimpleNamespace(brain=str(HERE / 'lab-brain'), engine=str(pkg / 'bin/stockfish14'),
                                           seed=case['seed'], rounds=0), 'candidate', case['color'][0])
    try:
        for turn, t in enumerate(case['turns'], 1):
            deadline = time.monotonic() + t['bank'] - min(2., t['bank']*.25)
            worker.send(player.wire(turn, '-', t['forced'], t['bank'], deadline, t['views']))
            r = worker.read(deadline)
            if not r or r.get('seq') != turn:
                raise ValueError(('missing worker reply', case['id'], turn))
            if r.get('empty'):
                result['abstained'] = f'empty belief on own turn {turn}'
                return result
            if (t['forced'] != '-' and r['choice'] != t['forced']) or r['choice'] == '-':
                raise ValueError(('unusable search', case['id'], turn, r['choice']))
        result['search'] = {k:r.get(k) for k in ('choice','positions','rootWorlds','iterations','expansions')}
        worker.send(f"LABPASS {case['order']}\n".encode())
        end = time.monotonic() + 240
        for version in case['order']:
            measure = worker.read(end)
            if not measure or measure['version'] != version or measure['cpu'] <= 0:
                raise ValueError(('measurement failure', measure))
            result['measurements'].append(measure)
        if worker.read(end) != {'labComplete': True}:
            raise ValueError('No final parent fingerprint check')
        return result
    finally:
        worker.close()


def summarize(rows):
    complete = [r for r in rows if r['measurements']]
    by_pair = {}
    for r in complete:
        pair = r['id'].split('-')[1]
        total = by_pair.setdefault(pair, [0., 0.])
        for m in r['measurements']:
            total[int(m['version']=='B')] += m['cpu']
    if not by_pair:
        return dict(passed=False, compared=0)
    pairs = sorted(by_pair)
    def saving(sample):
        a = sum(by_pair[p][0] for p in sample)
        b = sum(by_pair[p][1] for p in sample)
        return 1. - b/a
    rng = random.Random(330721)
    draws = sorted(saving(rng.choices(pairs,k=len(pairs))) for _ in range(10000))
    gain = saving(pairs)
    coverage = {(r['color'],r['target']) for r in complete}
    enough = len(complete)>=8 and len(coverage)==6
    return dict(compared=len(complete), perPairCpu=by_pair, openingPairs=len(pairs),
                saving=gain, pair95=[draws[249],draws[9749]],
                passed=enough and gain>=.08 and draws[249]>0)


def main():
    root = Path('/mnt/md0/jcliu/fow-arena-route/runs')
    prior = root/'rc13-castling-leaf-repair-20261130-v1'
    release = root/'rc13-castling-package-20261130-v1'
    sys.path.insert(0,str(prior/'lane_tools'))
    from field import PY, write
    from trap_study import acquire, reserved
    write_new(HERE/'started.json',dict(pid=os.getpid(),at=time.time()))
    for name, expected in json.loads((HERE/'inputs.json').read_text()).items():
        if digest(HERE/name)!=expected: raise ValueError(('changed input',name))
    old = release/'extracted'
    archived = release/'fogitos-v11-rc13-castling-fix.zip'
    if digest(archived)!=PACKAGE_HASH: raise ValueError('Parent ZIP changed')
    import zipfile
    with zipfile.ZipFile(archived) as z:
        for line in z.read('SHA256SUMS').decode().splitlines():
            sha,name=line.split(None,1)
            if digest(old/name)!=sha: raise ValueError(('changed parent',name))
    package = HERE/'candidate'
    shutil.copytree(old,package,ignore=shutil.ignore_patterns('__pycache__'))
    install(package/'native')
    while True:
        write(HERE/'progress.json',dict(stage='waiting for lane'))
        slots=acquire(1,[])
        if slots:break
        time.sleep(35)
    lane,handles=slots[0]
    def run(label, cmd, extra=None):
        while reserved() & set(lane): time.sleep(30)
        write(HERE/'progress.json',dict(stage=label,lane=lane))
        logfile=HERE/(label+'.log')
        env = {k:v for k,v in os.environ.items() if not k.startswith('FOW_')}
        env.update(extra or {})
        with logfile.open('x') as out:
            subprocess.run(['taskset','-c',','.join(map(str,lane)),'prlimit','--as=8589934592','--',
                            'timeout','--kill-after=10s','20m',*map(str,cmd)],cwd=HERE,env=env,stdout=out,
                           stderr=subprocess.STDOUT,pass_fds=tuple(h.fileno() for h in handles),check=True)
        return logfile
    flags=['c++','-std=c++17','-O3','-pthread']
    run('compile', [*flags,package/'native/brain.cpp','-o',package/'bin/brain'])
    run('compile-lab', [*flags,'-DFOW_SOLVER_LAB=1',package/'native/brain.cpp','-o',HERE/'lab-brain'])
    controls = []
    for label,pkg,fused in [('parent',old,'0'),('default',package,'0'),('fused',package,'1')]:
        log=run('parity-'+label,[PY,'-B',prior/'parity.py',pkg,prior/'parity'],{'FOW_FUSED_ROOT_VALUES':fused})
        controls.append(json.loads(log.read_text().strip().splitlines()[-1]))
    if controls[0]!=controls[1] or controls[0]!=controls[2]:
        raise ValueError('Six-decision fixed-work parity failure')
    rows=[]
    cases=json.loads(gzip.decompress((HERE/'cases.json.gz').read_bytes()))
    for case in cases:
        if not case['turns']:
            r=dict(id=case['id'],abstained='game ended before landmark',measurements=[])
        else:
            log=run(case['id'],[PY,'-B',HERE/'run.py',case['id']])
            r=json.loads(log.read_text().strip().splitlines()[-1])
        write_new(HERE/(case['id']+'.json'),r)
        if r['measurements']:
            for field in ('before','warm','after','groups','infos','nodes'):
                if len({m[field] for m in r['measurements']}) != 1:
                    raise ValueError(('fixed-work divergence',case['id'],field))
        rows.append(r)
    result=summarize(rows)
    result.update(package=PACKAGE_HASH,brain=digest(package/'bin/brain'),lab=digest(HERE/'lab-brain'),
                  lane=lane,parity=True,abstained=[r['id'] for r in rows if not r['measurements']])
    write_new(HERE/'decision.json',result)
    write(HERE/'progress.json',dict(stage='complete',passed=result['passed']))


if __name__=='__main__':
    if len(sys.argv)>1:
        cases=json.loads(gzip.decompress((HERE/'cases.json.gz').read_bytes()))
        print(json.dumps(play(next(c for c in cases if c['id']==sys.argv[1]))),flush=True)
    else:
        try:main()
        except Exception as exc:
            write_new(HERE/'error.json',dict(error=repr(exc)))
            raise

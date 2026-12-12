"""Qualify parity, Linux cost, then the actual timed search on player-private transcripts."""
import gzip
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import zipfile
from grade import kernel, native
from install import install

HERE = Path(__file__).resolve().parent
PLAN = json.loads((HERE/'protocol.json').read_text())
RUNS = Path('/mnt/md0/jcliu/fow-arena-route/runs')
RELEASE = RUNS/'rc13-castling-package-20261130-v1'
PRIOR = RUNS/'rc13-castling-leaf-repair-20261130-v1'
sys.path.insert(0,str(PRIOR/'lane_tools'))
from field import PY, write
from trap_study import acquire, reserved


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fresh(path,value):
    with path.open('x') as f:
        json.dump(value,f,indent=2,allow_nan=False)


def main():
    fresh(HERE/'started.json',dict(pid=os.getpid(),time=time.time()))
    if any(k.startswith('FOW_') for k in os.environ):
        raise ValueError('Inherited player settings')
    for name,sha in json.loads((HERE/'inputs.json').read_text()).items():
        if digest(HERE/name)!=sha: raise ValueError(('Damaged study input',name))
    archive=RELEASE/'fogitos-v11-rc13-castling-fix.zip'
    original=RELEASE/'extracted'
    if digest(archive)!=PLAN['checkpoint']:
        raise ValueError('RC13 archive changed')
    with zipfile.ZipFile(archive) as z:
        sums=z.read('SHA256SUMS')
        if sums!=(original/'SHA256SUMS').read_bytes(): raise ValueError('Changed manifest')
        for line in sums.decode().splitlines():
            sha,name=line.split(None,1)
            if digest(original/name)!=sha: raise ValueError(('Changed frozen component',name))
    write(HERE/'progress.json',dict(stage='waiting for one leased lane'))
    slots=acquire(1,[])
    while not slots:
        time.sleep(40)
        slots=acquire(1,[])
    lane,handles=slots[0]
    def run(tag,command,*,single=False,stdin=None):
        while set(lane)&reserved(): time.sleep(30)
        write(HERE/'progress.json',dict(stage=tag,lane=lane))
        path=HERE/(tag+'.log')
        cpus=str(lane[0]) if single else ','.join(map(str,lane))
        with path.open('x') as log:
            subprocess.run(['taskset','-c',cpus,'prlimit','--as=8589934592','--','timeout','--kill-after=10s',
                            '25m',*map(str,command)],cwd=HERE,stdout=log,stderr=subprocess.STDOUT,stdin=stdin,
                           pass_fds=tuple(h.fileno() for h in handles),check=True)
        return path
    pkg=HERE/'direct-player'
    shutil.copytree(original,pkg,ignore=shutil.ignore_patterns('__pycache__'))
    install(pkg/'native')
    flags=['c++','-O3','-pthread','-std=c++17']
    run('compile-probe',[*flags,'-DFOW_BULK_VISION=1','-I',pkg/'native',HERE/'probe.cpp','-o',HERE/'probe'])
    fixture=HERE/'positions.tsv'
    with fixture.open('xb') as f: f.write(gzip.decompress((HERE/'positions.tsv.gz').read_bytes()))
    with fixture.open('rb') as inp:
        log=run('kernel',[HERE/'probe'],single=True,stdin=inp)
    tree=kernel(log.read_text())
    fresh(HERE/'kernel.json',tree)
    if not tree['passed']:
        write(HERE/'decision.json',dict(passed=False,stage='kernel',result=tree))
        write(HERE/'progress.json',dict(stage='complete',passed=False))
        return
    run('compile-player',[*flags,'-DFOW_BULK_VISION=1',pkg/'native/brain.cpp','-o',pkg/'bin/brain'])
    # Use the same launcher and model files, then verify the isolated list of changes.
    with zipfile.ZipFile(archive) as z:
        changed={n for n in z.namelist() if n!='SHA256SUMS' and (pkg/n).read_bytes()!=z.read(n)}
    if changed!={'native/belief.cpp','bin/brain'}: raise ValueError(('Unexpected release changes',changed))
    constituents=sorted([line.split(None,1)[1] for line in sums.decode().splitlines()]+['native/vision.hpp'])
    (pkg/'SHA256SUMS').write_text(''.join(digest(pkg/n)+'  '+n+'\n' for n in constituents))
    fresh(HERE/'build.json',dict(parent=PLAN['checkpoint'],brain=digest(pkg/'bin/brain'),manifest=digest(pkg/'SHA256SUMS'),
                                 belief=digest(pkg/'native/belief.cpp'),vision=digest(pkg/'native/vision.hpp')))
    controls=[]
    for arm,p in [('stock',original),('direct',pkg)]:
        log=run('parity-'+arm,[PY,'-B',PRIOR/'parity.py',p,PRIOR/'parity'])
        controls.append(json.loads(log.read_text().strip().splitlines()[-1]))
    if controls[0]!=controls[1]: raise ValueError('Release six-decision parity failed')
    fresh(HERE/'parity.json',controls)
    cases=json.loads(gzip.decompress((HERE/'private.json.gz').read_bytes()))
    legal=json.loads((HERE/'audit-legal.json').read_text())
    records=[]
    for case in cases:
        name=case['id']
        rec={k:case[k] for k in ('id','target','pair','color')}
        if not case['turns']:
            rec['abstained']='short game'
        else:
            order=[('stock',original),('direct',pkg)]
            if (case['pair']+int(case['color']=='black'))%2: order.reverse()
            for arm,p in order:
                log=run(name+'-'+arm,[PY,'-B',HERE/'worker.py',p,name])
                trace=json.loads(log.read_text().strip().splitlines()[-1])
                if len(trace)!=case['target'] or trace[-1]['choice'] not in legal[name]:
                    raise ValueError(('Illegal move or incomplete transcript',name,arm))
                rec[arm]=trace
        fresh(HERE/(name+'.json'),rec)
        records.append(rec)
    result=native(records)
    fresh(HERE/'decision.json',dict(stage='private timed search',**result))
    write(HERE/'progress.json',dict(stage='complete',passed=result['passed'],compared=result['compared']))


if __name__=='__main__':
    try:
        main()
    except Exception as exc:
        write(HERE/'error.json',dict(error=repr(exc)))
        raise

"""Run the paired estimator readout on one fully leased arena lane."""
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
from grade import evaluate
from install import install

HERE=Path(__file__).resolve().parent
PLAN=json.loads((HERE/'protocol.json').read_text())
RUNS=Path('/mnt/md0/jcliu/fow-arena-route/runs')
RELEASE=RUNS/'rc13-castling-package-20261130-v1'
PRIOR=RUNS/'rc13-castling-leaf-repair-20261130-v1'
sys.path.insert(0,str(PRIOR/'lane_tools'))
from field import PY, write
from trap_study import acquire, reserved


def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()


def new(p,v):
    with p.open('x') as f:json.dump(v,f,indent=2,allow_nan=False)


def main():
    new(HERE/'started.json',dict(pid=os.getpid(),at=time.time()))
    if any(k.startswith('FOW_') for k in os.environ):raise ValueError('Inherited flags')
    for n,h in json.loads((HERE/'inputs.json').read_text()).items():
        if sha(HERE/n)!=h:raise ValueError(('Changed study input',n))
    original=RELEASE/'extracted'
    archive=RELEASE/'fogitos-v11-rc13-castling-fix.zip'
    if sha(archive)!=PLAN['checkpoint']:raise ValueError('Incorrect checkpoint')
    with zipfile.ZipFile(archive) as z:
        manifest=z.read('SHA256SUMS')
        if (original/'SHA256SUMS').read_bytes()!=manifest:raise ValueError('Changed manifest')
        for line in manifest.decode().splitlines():
            h,n=line.split(None,1)
            if sha(original/n)!=h:raise ValueError(('Changed frozen component',n))
    write(HERE/'progress.json',dict(stage='waiting for one leased lane'))
    slots=acquire(1,[])
    while not slots:
        time.sleep(45)
        slots=acquire(1,[])
    lane,handles=slots[0]
    def run(name,cmd,settings=None):
        while reserved() & set(lane):time.sleep(30)
        write(HERE/'progress.json',dict(stage=name,lane=lane,completed=len(list((HERE/'sealed').glob('*.json')))))
        with (HERE/(name+'.log')).open('x') as f:
            subprocess.run(['taskset','-c',','.join(map(str,lane)),'prlimit','--as=8589934592','--',
                'timeout','--kill-after=10s','20m',*map(str,cmd)],check=True,cwd=HERE,stdout=f,stderr=subprocess.STDOUT,
                env=dict(os.environ,**(settings or {})),pass_fds=tuple(h.fileno() for h in handles))
        return HERE/(name+'.log')
    pkg=HERE/'candidate'
    shutil.copytree(original,pkg,ignore=shutil.ignore_patterns('__pycache__'))
    install(pkg/'native')
    cmd=['c++','-std=c++17','-O3','-pthread']
    run('build-player',[*cmd,pkg/'native/brain.cpp','-o',pkg/'bin/brain'])
    run('build-lab',[*cmd,'-DFOW_REPLY_LIKELIHOOD_LAB',pkg/'native/brain.cpp','-o',HERE/'lab-brain'])
    with zipfile.ZipFile(archive) as z:
        delta={n for n in z.namelist() if n!='SHA256SUMS' and z.read(n)!=(pkg/n).read_bytes()}
    if delta!={'native/brain.cpp','native/search.hpp','bin/brain'}:raise ValueError(('Unexpected build changes',delta))
    files=sorted([line.split(None,1)[1] for line in manifest.decode().splitlines()]+['native/readout.hpp'])
    (pkg/'SHA256SUMS').write_text(''.join(sha(pkg/n)+'  '+n+'\n' for n in files))
    def last_json(p):return json.loads(p.read_text().splitlines()[-1])
    baseline=last_json(run('control-stock',[PY,'-B',PRIOR/'parity.py', original,PRIOR/'parity']))
    default=last_json(run('control-default',[PY,'-B',PRIOR/'parity.py', pkg,PRIOR/'parity']))
    if baseline!=default:raise ValueError('Six-decision default-off parity failed')
    new(HERE/'build.json',dict(parent=PLAN['checkpoint'],candidate=sha(pkg/'bin/brain'),manifest=sha(pkg/'SHA256SUMS'),
                               lab=sha(HERE/'lab-brain'),fixedWork=default))
    cases=json.loads(gzip.decompress((HERE/'private.json.gz').read_bytes()))
    if len({c['id'] for c in cases})!=60:raise ValueError('Bad private cases')
    inputs=HERE/'private';inputs.mkdir();out=HERE/'sealed';out.mkdir()
    for c in cases:new(inputs/(c['id']+'.json'),c)
    for color in ('white','black'):
        c=next(c for c in cases if c['color']==color and c['turns'])
        r=last_json(run('fixture-'+color,[PY,'-B',HERE/'lab.py',pkg,inputs/(c['id']+'.json'),'fixture']))
        if r['status']!='sealed':raise ValueError(('Failed start-position fixture',r))
    for c in cases:
        r=last_json(run(c['id'],[PY,'-B',HERE/'lab.py',pkg,inputs/(c['id']+'.json')])) if c['turns'] else dict(id=c['id'],status='short')
        new(out/(c['id']+'.json'),r)
    answers=json.loads(gzip.decompress((HERE/'grading.json.gz').read_bytes()))
    result=evaluate(cases,{f.stem:json.loads(f.read_text()) for f in out.glob('*.json')},answers)
    new(HERE/'decision.json',result)
    write(HERE/'progress.json',dict(stage='complete',passed=result['passed'],completed=len(cases)))


if __name__=='__main__':
    try:main()
    except Exception as e:
        write(HERE/'error.json',dict(error=repr(e)))
        raise

"""Verify the isolated explicit-score fix against bundled Stockfish and old search."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE/'lane_tools'))
from field import ARENA,LEASES,PY,verify,write
from trap_study import acquire,reserved
from install import install

def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()

def main():
    if any(s.startswith('FOW_') for s in os.environ):raise ValueError('Unexpected engine flags')
    with (HERE/'started.json').open('x') as f:json.dump(dict(pid=os.getpid(),at=time.time()),f)
    for n,h in json.loads((HERE/'inputs.json').read_text()).items():
        if sha(HERE/n)!=h:raise ValueError(n)
    stock=ARENA/'release/v11-rc13'; copy=HERE/'repaired'
    verify(stock,'7eae093c107873334381d59cd0f8d1523ba81574a06f3925bc67e70525e8dade')
    shutil.copytree(stock,copy,ignore=shutil.ignore_patterns('__pycache__'))
    install(copy/'native');(HERE/'fixture_uci.py').chmod(0o700)
    LEASES.mkdir(exist_ok=True)
    while True:
        write(HERE/'progress.json',dict(stage='waiting for lane'))
        slots=acquire(1,[])
        if slots:break
        time.sleep(35)
    lane,locks=slots[0]
    def invoke(label,args):
        while reserved()&set(lane):time.sleep(30)
        write(HERE/'progress.json',dict(stage=label,lane=lane))
        with (HERE/(label+'.log')).open('x') as out:
            subprocess.run(['taskset','-c',','.join(map(str,lane)),'prlimit','--as=8589934592','--','timeout',
                 '--kill-after=10s','20m',*map(str,args)],stdout=out,stderr=subprocess.STDOUT,check=True,cwd=HERE,
                 pass_fds=tuple(f.fileno() for f in locks))
    invoke('compile-fixture',['c++','-O2','-pthread','-std=c++17','-I',copy/'native',HERE/'fixture.cpp','-o',HERE/'fixture'])
    invoke('real-and-parser-cases',[HERE/'fixture',copy/'bin/stockfish14',HERE/'fixture_uci.py'])
    invoke('compile-brain',['c++','-O3','-pthread','-std=c++17',copy/'native/brain.cpp','-o',copy/'bin/brain'])
    tests=[]
    for name,package in [('stock',stock),('off',copy)]:
        label='parity-'+name
        invoke(label,[PY,'-B',HERE/'parity.py',package,HERE/'parity'])
        tests.append(json.loads((HERE/(label+'.log')).read_text().splitlines()[-1]))
    if tests[0]!=tests[1]:raise ValueError('Default-off parity failed')
    write(HERE/'decision.json',dict(passed=True,brain=sha(copy/'bin/brain'),runtime=sha(copy/'native/runtime.hpp'),
          fixture=(HERE/'real-and-parser-cases.log').read_text().strip(),parity=tests[0]))
    write(HERE/'progress.json',dict(stage='complete'))
if __name__=='__main__':
    try:main()
    except Exception as error:
        write(HERE/'error.json',dict(error=repr(error)));raise

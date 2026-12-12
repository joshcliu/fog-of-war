"""Qualify the exact RC16 ZIP on an idle leased Sketch5 lane using the arena-format checker."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

study=Path(sys.argv[1]).resolve()
runs=study.parent
root=runs.parent
prior=runs/'rc13-clock-validation-20261130-v1'
sys.path.insert(0,str(prior))
import run as host
sys.path.insert(0,str(prior/'capacity'))
from capacity import available

dest=study/'submission-check'
dest.mkdir()
try:
    receipt=json.loads((study/'preflight.json').read_text())['package']
    archive=study/(receipt['package']+'.zip')
    if hashlib.sha256(archive.read_bytes()).hexdigest()!=receipt['sha256']:raise ValueError('Wrong ZIP')
    leases=[]
    while not leases:
        leases=available(1,[])
        if not leases:time.sleep(15)
    lane,handles=leases[0]
    os.sched_setaffinity(0,lane)
    script=(root/'src/zip_check.py').read_text()
    anchor='os.sched_setaffinity(0,{60,188,61,189})'
    if script.count(anchor)!=1:raise ValueError('Unrecognized checker affinity')
    checker=dest/'checker.py'
    checker.write_text(script.replace(anchor,'assert len(os.sched_getaffinity(0)) == 4'))
    with (dest/'checker.log').open('x') as log:
        subprocess.run(['prlimit','--as=8589934592','--',host.PY,'-Bu',checker,archive],
                       stdout=log,stderr=subprocess.STDOUT,check=True,timeout=2700)
    lines=(dest/'checker.log').read_text().splitlines()
    games=[l for l in lines if l.startswith('candidate as ')]
    if len(games)!=2 or any('failed side None' not in l for l in games) or 'build.sh exit 0 | files not OK: 0' not in lines:
        raise ValueError(('Package verification failed',lines[-4:]))
    host.write(dest/'decision.json',dict(sha256=receipt['sha256'],games=games,cpus=lane))
except Exception as e:
    host.write(dest/'error.json',dict(error=repr(e)))
    raise


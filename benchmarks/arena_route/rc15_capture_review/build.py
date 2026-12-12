"""Build RC15 on a leased Sketch5 lane, preserving the exact frozen parent."""
from pathlib import Path
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
import zipfile
from install import install, replace

HERE=Path(__file__).resolve().parent
ROOT=Path('/mnt/md0/jcliu/fow-arena-route')
PRIOR=ROOT/'runs/rc13-castling-leaf-repair-20261130-v1'
sys.path.insert(0,str(PRIOR/'lane_tools'))
from field import PY, verify, write
from trap_study import acquire


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build():
    plan=json.loads((HERE/'protocol.json').read_text())
    parent=ROOT/'release'/plan['base']
    verify(parent,plan['baseSHA256'])
    slots=[]
    while not slots:
        slots=acquire(1,[])
        if not slots: time.sleep(10)
    lane,handles=slots[0]
    os.sched_setaffinity(0,lane)
    pkg=HERE/'v11-rc15'
    shutil.copytree(parent,pkg,ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
    install(pkg)
    for name,src,out in [('worker',pkg/'native/brain.cpp',pkg/'bin/brain'),('fixture',HERE/'fixture.cpp',HERE/'fixture')]:
        subprocess.run(['c++','-O3','-std=c++17','-pthread','-I',pkg/'native',src,'-o',out],check=True)
    subprocess.run([HERE/'fixture'],check=True)

    baseline_parity=(PRIOR/'parity.py').read_text()
    instrument=replace(baseline_parity,'rows = {}','os.environ["FOW_CAPTURE_REVIEW"]="0"\nrows = {}')
    parity=HERE/'parity-off.py'
    parity.write_text(instrument)
    receipts=[json.loads(subprocess.check_output([PY,'-B',parity,p,PRIOR/'parity'],text=True)) for p in (parent,pkg)]
    if receipts[0]!=receipts[1]: raise ValueError('Fixed-work release parity')
    write(HERE/'parity.json',receipts[0])
    with zipfile.ZipFile(parent.with_suffix('.zip')) as z:
        files={i.filename for i in z.infolist() if not i.is_dir()}
    files.add('native/capture_review.hpp')
    (pkg/'SHA256SUMS').write_text(''.join(sha(pkg/n)+'  '+n+'\n' for n in sorted(files-{'SHA256SUMS'})))
    subprocess.run(['bash','build.sh'],cwd=pkg,check=True)
    archive=HERE/'fogitos-v11-rc15-capture-review.zip'
    with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for n in sorted(files):
            info=zipfile.ZipInfo(n,(2026,12,1,0,0,0))
            info.external_attr=((0o100755 if n in ('run.sh','build.sh','bin/brain','bin/stockfish14') else 0o100644)<<16)
            z.writestr(info,(pkg/n).read_bytes(),compress_type=zipfile.ZIP_DEFLATED,compresslevel=6)
    write(HERE/'built.json',dict(archive=archive.name,sha256=sha(archive),brain=sha(pkg/'bin/brain'),lane=lane,
        parentSHA256=plan['baseSHA256'],fixedWorkParity=True,tacticalFixtures=True))
    checker=(ROOT/'src/zip_check.py').read_text()
    checker=replace(checker,'os.sched_setaffinity(0,{60,188,61,189})','assert len(os.sched_getaffinity(0))==4')
    (HERE/'checker.py').write_text(checker)
    with (HERE/'checker.log').open('x') as f:
        subprocess.run([PY,'-u','-B',HERE/'checker.py',archive],stdout=f,stderr=subprocess.STDOUT,check=True,timeout=2700)
    lines=(HERE/'checker.log').read_text().splitlines()
    games=[x for x in lines if x.startswith('candidate as ')]
    if len(games)!=2 or not all('failed side None' in x for x in games) or 'build.sh exit 0 | files not OK: 0' not in lines:
        raise ValueError(('Arena checker',lines))
    write(HERE/'qualified.json',dict(sha256=sha(archive),arenaGames=games))


if __name__=='__main__':
    try: build()
    except Exception as e:
        write(HERE/'error.json',dict(error=repr(e)));raise

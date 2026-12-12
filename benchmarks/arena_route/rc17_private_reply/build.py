"""Build the exact release ZIP, test the solver, and qualify the extracted package."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import time
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

from install import install, replace


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build(here, root, plan, host, available):
    parent=root/'release'/plan['base']
    target=here/'v11-rc17'
    lease=[]
    while not lease:
        lease=available(1, [])
        if not lease:
            time.sleep(20)
    lane, handles=lease[0]
    affinity=os.sched_getaffinity(0)
    try:
        os.sched_setaffinity(0, lane)
        shutil.copytree(parent,target,ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
        install(target)
        with ZipFile(parent.with_suffix('.zip')) as original:
            names=sorted(i.filename for i in original.infolist() if not i.is_dir())
            changed={n for n in names if (target/n).read_bytes()!=original.read(n)}
            if changed!={'README.md','native/search.hpp','native/brain.cpp','launch.py'}:
                raise ValueError(('Unexpected source changes',changed))
        for src,exe in [(target/'native/brain.cpp',target/'bin/brain'),(here/'fixture.cpp',here/'fixture')]:
            subprocess.run(['prlimit','--as=8589934592','--','c++','-O3','-std=c++17','-pthread',
                            '-I',target/'native',src,'-o',exe],check=True)
        subprocess.run([here/'fixture',target/'model/policy.bin'],check=True)
        prior=root/'runs/rc13-castling-leaf-repair-20261130-v1'
        off_script=here/'parity-off.py'
        off_script.write_text(replace((prior/'parity.py').read_text(),'rows = {}',
                                      'os.environ["FOW_PRIVATE_REPLY_SHARE"]="0"\nrows = {}'))
        def replay(script,pkg):
            return json.loads(subprocess.check_output([host.PY,'-B',script,pkg,prior/'parity']))
        off=replay(off_script,target)
        if off!=replay(off_script,parent):
            raise ValueError('Different choices, beliefs or strategies with the flag disabled')
        on_script=here/'parity-on.py'
        on_script.write_text(replace((prior/'parity.py').read_text(),"'choice','positions','iterations','expansions','strategy'",
                                      "'choice','positions','iterations','expansions','strategy','privateReplySets'"))
        on=replay(on_script,target)
        if not all(any(r['privateReplySets']>0 for r in side) for side in on.values()):
            raise ValueError('No opponent model activation on a fixture seat')
        host.write(here/'mechanism.json',dict(fixture=True,off=off,on=on))
        names=sorted(names+['native/private_features.hpp'])
        (target/'SHA256SUMS').write_text(''.join(sha(target/n)+'  '+n+'\n' for n in names if n!='SHA256SUMS'))
        archive=target.with_suffix('.zip')
        with ZipFile(archive,'x') as z:
            for n in names:
                info=ZipInfo(n,(2026,12,1,0,0,0))
                info.external_attr=(0o100755 if n in ('run.sh','build.sh','bin/brain','bin/stockfish14') else 0o100644)<<16
                z.writestr(info,(target/n).read_bytes(),compress_type=ZIP_DEFLATED,compresslevel=6)
        digest=sha(archive)
        host.verify(target,digest)
        checker=here/'checker.py'
        checker.write_text(replace((root/'src/zip_check.py').read_text(),
            'os.sched_setaffinity(0,{60,188,61,189})','assert len(os.sched_getaffinity(0))==4'))
        with (here/'checker.log').open('x') as log:
            subprocess.run(['prlimit','--as=8589934592','--',host.PY,'-Bu',checker,archive],cwd=here,
                           stdout=log,stderr=subprocess.STDOUT,timeout=2700,check=True)
        lines=(here/'checker.log').read_text().splitlines()
        games=[s for s in lines if s.startswith('candidate as ')]
        if len(games)!=2 or not all('failed side None' in s for s in games) or 'build.sh exit 0 | files not OK: 0' not in lines:
            raise ValueError(('ZIP check failed',games))
        host.write(here/'qualified.json',dict(archive=archive.name,sha256=digest,worker=sha(target/'bin/brain'),
                                              parent=plan['baseSHA256'],games=games))
        return target,digest
    finally:
        os.sched_setaffinity(0, affinity)
        for h in handles:
            h.close()

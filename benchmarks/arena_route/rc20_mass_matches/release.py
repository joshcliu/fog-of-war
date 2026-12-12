"""Package the exact production executable qualified in the prior held-out fork study."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from zipfile import ZipFile

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def qualify(here,root,plan,host,acquire):
    leases=[]
    while not leases:
        leases=acquire(1,[])
        if not leases:time.sleep(15)
    lane,handles=leases[0];previous=os.sched_getaffinity(0)
    try:
        os.sched_setaffinity(0,lane)
        locked=here.parent/plan['prerequisite']
        mechanisms=json.loads((locked/'complete.json').read_text())
        pure=locked/'candidate'
        if not (digest(pure/'bin/brain')==mechanisms['sha256']['candidate']==plan['pureWorkerSHA256']):
            raise ValueError('Private-tested pure candidate changed')
        reference=here.parent/'rc18-quiet-frontier-20261202-v1'
        sys.path.insert(0,str(reference))
        spec=importlib.util.spec_from_file_location('release_helpers',reference/'build.py')
        util=importlib.util.module_from_spec(spec);spec.loader.exec_module(util)
        target=here/plan['candidate'];parent=root/'release'/plan['base']
        with ZipFile(parent.with_suffix('.zip')) as archive:
            names=sorted(i.filename for i in archive.infolist() if not i.is_dir())
            changed=[n for n in names if (pure/n).read_bytes()!=archive.read(n)]
        if set(changed)!={'native/search.hpp','bin/brain'}:raise ValueError(('unexpected changes',changed))
        if digest(pure/'native/conserve.hpp')!=digest(locked/'conserve.hpp'):
            raise ValueError('Unrecognized installed header')
        names=sorted([*names,'native/conserve.hpp'])
        target.mkdir()
        for name in names:
            path=target/name;path.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(pure/name,path)
        launch=target/'launch.py'
        text=util.edit_once(launch.read_text(),'DEFAULTS = {','DEFAULTS = {\n    "FOW_CONSERVE_SURVIVOR_MASS": "1",')
        launch.write_text(text.replace('v11-rc12c','v11-rc20'))
        readme=target/'README.md'
        readme.write_text('# Fogitos v11 RC20\n\nRC20 derives from castling-fixed RC12c. Each retained carried history of a weighted board receives an equal share of its selected model mass after pruning. The arena launcher enables FOW_CONSERVE_SURVIVOR_MASS. Set the value to 0 to reproduce the base behavior.\n\n'+readme.read_text())
        fixture=locked/'fixture'
        subprocess.run([fixture],check=True)
        prior=root/'runs/rc13-castling-leaf-repair-20261130-v1'
        parity=here/'parity-off.py'
        parity.write_text(util.edit_once((prior/'parity.py').read_text(),'rows = {}',f"os.environ[{plan['flag']!r}]='0'\nrows = {{}}"))
        def replay(pkg):
            return json.loads(subprocess.check_output([host.PY,'-B',parity,pkg,prior/'parity']))
        verified=replay(target)
        if verified!=replay(parent):raise ValueError('feature-off package parity failed')
        host.write(here/'mechanism.json',dict(flagOff=verified,worker=digest(target/'bin/brain'),fixture=True))
        archive=util.pack(target,names);sha=digest(archive);host.verify(target,sha)
        checker=here/'checker.py'
        checker.write_text(util.edit_once((root/'src/zip_check.py').read_text(),'os.sched_setaffinity(0,{60,188,61,189})','assert len(os.sched_getaffinity(0))==4'))
        log=here/'checker.log'
        with log.open('x') as output:
            subprocess.run(['prlimit','--as=8589934592','--',host.PY,'-Bu',checker,archive],cwd=here,stdout=output,stderr=subprocess.STDOUT,timeout=2700,check=True)
        lines=log.read_text().splitlines();games=[s for s in lines if s.startswith('candidate as ')]
        if len(games)!=2 or not all('failed side None' in s for s in games) or 'build.sh exit 0 | files not OK: 0' not in lines:
            raise ValueError(('ZIP qualification',games))
        host.write(here/'qualified.json',dict(archive=archive.name,sha256=sha,parent=plan['baseSHA256'],worker=digest(target/'bin/brain'),games=games))
        return target,sha
    finally:
        os.sched_setaffinity(0,previous)
        for h in handles:h.close()

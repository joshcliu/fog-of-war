"""Reserve this one study name and dispatch the immutable bundle to Sketch5."""
import hashlib
import io
import json
from pathlib import Path
import shlex
import subprocess
import tarfile

HERE=Path(__file__).resolve().parent
FILES=('protocol.json','install.py','study.py','build.py','fixture.cpp','estimate.py')
if __name__=='__main__':
    plan=json.loads((HERE/'protocol.json').read_text())
    parts={n:(HERE/n).read_bytes() for n in FILES}
    parts['private_features.hpp']=(HERE.parent/'rc13_followup/move_memory/private_features.hpp').read_bytes()
    manifest=''.join(hashlib.sha256(b).hexdigest()+'  '+n+'\n' for n,b in parts.items())
    parts['sources.sha256']=manifest.encode()
    buf=io.BytesIO()
    with tarfile.open(fileobj=buf,mode='w:gz') as z:
        for name,blob in parts.items():
            entry=tarfile.TarInfo(name);entry.size=len(blob);z.addfile(entry,io.BytesIO(blob))
    dest='/mnt/md0/jcliu/fow-arena-route/runs/'+plan['id']
    directory=HERE.parents[2]/'results/arena-route'/plan['id']
    directory.mkdir(exist_ok=True)
    launch='nohup python3 -Bu study.py </dev/null >controller.log 2>&1 & echo $!'
    cmd=f'umask 077 && mkdir {shlex.quote(dest)} && cd {shlex.quote(dest)} && tar xzf - && sha256sum --quiet -c sources.sha256 && sh -c {shlex.quote(launch)}'
    result=subprocess.check_output(['python3',HERE.parent/'tools/remote.py','--stdin',cmd],input=buf.getvalue())
    receipt=dict(study=plan['id'],pid=int(result.strip()),sources=manifest,remote=dest)
    with (directory/'dispatch.json').open('x') as f:json.dump(receipt,f,indent=2)
    print(json.dumps(receipt))

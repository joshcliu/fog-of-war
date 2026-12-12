"""Create an exclusive study directory and detach its single Sketch5 controller."""
import hashlib
import io
import json
from pathlib import Path
import shlex
import subprocess
import tarfile

if __name__=='__main__':
    here=Path(__file__).resolve().parent
    study=json.loads((here/'protocol.json').read_text())['id']
    sources={n:(here/n).read_bytes() for n in ('protocol.json','study.py','package.py','estimate.py')}
    manifest=''.join(hashlib.sha256(b).hexdigest()+'  '+n+'\n' for n,b in sources.items())
    sources['sources.sha256']=manifest.encode()
    buf=io.BytesIO()
    with tarfile.open(fileobj=buf,mode='w:gz') as archive:
        for name,data in sources.items():
            entry=tarfile.TarInfo(name)
            entry.size=len(data)
            archive.addfile(entry,io.BytesIO(data))
    destination='/mnt/md0/jcliu/fow-arena-route/runs/'+study
    launch='nohup python3 -Bu study.py </dev/null >controller.log 2>&1 & echo $!'
    command=f'umask 077 && mkdir {shlex.quote(destination)} && cd {shlex.quote(destination)} && tar xzf - && sha256sum --quiet -c sources.sha256 && sh -c {shlex.quote(launch)}'
    reply=subprocess.run(['python3',here.parent/'tools/remote.py','--stdin',command],input=buf.getvalue(),
                         stdout=subprocess.PIPE,check=True)
    receipt=dict(study=study,remote=destination,pid=int(reply.stdout.strip()),sources=manifest)
    directory=here.parents[2]/'results/arena-route'/study
    directory.mkdir(exist_ok=True,parents=True)
    with (directory/'dispatch.json').open('x') as f:json.dump(receipt,f,indent=2)
    print(json.dumps(receipt))


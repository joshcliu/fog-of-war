"""Publish one immutable overnight study directory and obtain its remote process receipt."""
import hashlib
import io
import json
from pathlib import Path
import shlex
import subprocess
import tarfile

HERE = Path(__file__).resolve().parent
if __name__ == '__main__':
    protocol=json.loads((HERE/'protocol.json').read_text())
    paths={n:HERE/n for n in ('protocol.json','overnight.py','score.py','diagnostics.py')}
    paths['archived_recaptures.py']=HERE.parent/'analysis/rc12c_recaptures.py'
    files={n:p.read_bytes() for n,p in paths.items()}
    files['sources.sha256']=''.join(hashlib.sha256(b).hexdigest()+'  '+n+'\n' for n,b in files.items()).encode()
    out=io.BytesIO()
    with tarfile.open(fileobj=out,mode='w:gz') as archive:
        for name,data in files.items():
            info=tarfile.TarInfo(name)
            info.size=len(data)
            archive.addfile(info,io.BytesIO(data))
    path='/mnt/md0/jcliu/fow-arena-route/runs/'+protocol['id']
    command='nohup python3 -Bu overnight.py </dev/null >controller.log 2>&1 & echo $!'
    shell=f'umask 077 && mkdir {shlex.quote(path)} && cd {shlex.quote(path)} && tar xzf - && sha256sum --quiet -c sources.sha256 && sh -c {shlex.quote(command)}'
    remote=str(HERE.parent/'tools/remote.py')
    reply=subprocess.run(['python3',remote,'--stdin',shell],input=out.getvalue(),stdout=subprocess.PIPE,check=True)
    receipt=dict(study=protocol['id'],remote=path,pid=int(reply.stdout.strip()),
                 sourceManifest=files['sources.sha256'].decode())
    dest=HERE.parents[2]/'results/arena-route'/protocol['id']
    dest.mkdir(parents=True,exist_ok=True)
    with (dest/'dispatch-receipt.json').open('x') as f:json.dump(receipt,f,indent=2)
    print(json.dumps(receipt))


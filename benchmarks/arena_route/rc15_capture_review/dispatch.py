"""Stage an immutable study directory and start its detached coordinator exactly once."""
import hashlib
import io
import json
from pathlib import Path
import shlex
import subprocess
import sys
import tarfile

HERE=Path(__file__).resolve().parent
REMOTE=HERE.parents[0]/'tools/remote.py'
RUNS='/mnt/md0/jcliu/fow-arena-route/runs/'
FILES={'build':['protocol.json','install.py','build.py','capture_review.hpp','fixture.cpp'],
       'study':['protocol.json','study.py','forks.py','field.py']}
if __name__=='__main__':
    kind=sys.argv[1]
    spec=json.loads((HERE/'protocol.json').read_text())
    name=spec['id']+('-build' if kind=='build' else '')
    path=RUNS+name
    contents={f:(HERE/f).read_bytes() for f in FILES[kind]}
    contents['sources.sha256']=''.join(hashlib.sha256(b).hexdigest()+'  '+f+'\n' for f,b in contents.items()).encode()
    archive=io.BytesIO()
    with tarfile.open(fileobj=archive,mode='w:gz') as tar:
        for f,b in contents.items():
            info=tarfile.TarInfo(f);info.size=len(b);tar.addfile(info,io.BytesIO(b))
    # The exclusive mkdir covers source and start ownership, including a repeated local invocation.
    entry=kind+'.py'
    launch=f"nohup python3 -Bu {entry} >controller.log 2>&1 </dev/null & echo $!"
    shell=f"umask 077 && mkdir {shlex.quote(path)} && cd {shlex.quote(path)} && tar xzf - && sha256sum --quiet -c sources.sha256 && sh -c {shlex.quote(launch)}"
    subprocess.run([sys.executable,REMOTE,'--stdin',shell],input=archive.getvalue(),check=True)

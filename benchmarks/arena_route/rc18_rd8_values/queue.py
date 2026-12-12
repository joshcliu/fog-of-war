"""Atomically reserve and launch the sealed diagnostic on one shared Sketch5 lane."""
import hashlib
import io
import json
from pathlib import Path
import shlex
import subprocess
import tarfile

HERE = Path(__file__).resolve().parent
RESULTS = HERE.parents[2] / 'results/arena-route'
FILES = ('values.inc', 'probe.py', 'queue.py', 'plan.json')
if __name__ == '__main__':
    study = 'rc18-rd8-root-action-values-20261202-v1'
    local = RESULTS / study
    receipt = local / 'dispatch.json'
    if receipt.exists():
        raise SystemExit('This study already has a dispatch receipt')
    local.mkdir(exist_ok=True)
    parts = {name: (HERE / name).read_bytes() for name in FILES}
    manifest = ''.join(f'{hashlib.sha256(blob).hexdigest()}  {name}\n' for name, blob in parts.items())
    parts['sources.sha256'] = manifest.encode()
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode='w:gz') as archive:
        for name, blob in parts.items():
            ent = tarfile.TarInfo(name)
            ent.size = len(blob)
            archive.addfile(ent, io.BytesIO(blob))
    dest = '/mnt/md0/jcliu/fow-arena-route/runs/' + study
    launch = 'nohup python3 -Bu probe.py </dev/null >controller.log 2>&1 & echo $!'
    cmd = (f'umask 077 && mkdir {shlex.quote(dest)} && cd {shlex.quote(dest)} && tar xzf - '
           f'&& sha256sum --quiet -c sources.sha256 && sh -c {shlex.quote(launch)}')
    pid = int(subprocess.check_output(['python3', HERE.parent / 'tools/remote.py', '--stdin', cmd],
                                      input=buffer.getvalue()).strip())
    with receipt.open('x') as f:
        json.dump(dict(study=study, pid=pid, remote=dest, sources=manifest), f, indent=2)
    print(study, pid)

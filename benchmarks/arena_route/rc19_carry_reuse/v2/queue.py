"""Atomically reserve and launch the sealed diagnostic on one shared Sketch5 lane."""
import hashlib
import io
import json
from pathlib import Path
import shlex
import subprocess
import tarfile

HERE = Path(__file__).resolve().parent
RESULTS = HERE.parents[3] / 'results/arena-route'
FILES=('plan.json','inputs.json','benchmark.py','cap_install.py','cap_session.hpp','cap_fixture.cpp','queue.py')
if __name__ == '__main__':
    plan = json.loads((HERE / 'plan.json').read_text())
    study = plan['id']
    local = RESULTS / study
    receipt = local / 'dispatch.json'
    if receipt.exists():
        raise SystemExit('This study already has a dispatch receipt')
    local.mkdir(exist_ok=True)
    parts = {name: (HERE / name).read_bytes() for name in FILES}
    parts.update({n:(HERE.parent/n).read_bytes() for n in ('fixture.cpp','verify.hpp','install.py','transitions.hpp')})
    parts['prior-report.py'] = (HERE.parents[1] / 'rc18_carry_audit/report.py').read_bytes()
    parts['prior-decision.json'] = (RESULTS / 'rc18-carry-selection-audit-20261201-v1/decision.json').read_bytes()
    manifest = ''.join(f'{hashlib.sha256(blob).hexdigest()}  {name}\n' for name, blob in parts.items())
    parts['sources.sha256'] = manifest.encode()
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode='w:gz') as archive:
        for name, blob in parts.items():
            ent = tarfile.TarInfo(name)
            ent.size = len(blob)
            archive.addfile(ent, io.BytesIO(blob))
    dest = '/mnt/md0/jcliu/fow-arena-route/runs/' + study
    launch = 'nohup python3 -Bu benchmark.py </dev/null >controller.log 2>&1 & echo $!'
    cmd = (f'umask 077 && mkdir {shlex.quote(dest)} && cd {shlex.quote(dest)} && tar xzf - '
           f'&& sha256sum --quiet -c sources.sha256 && sh -c {shlex.quote(launch)}')
    pid = int(subprocess.check_output(['python3', HERE.parents[1] / 'tools/remote.py', '--stdin', cmd],
                                      input=buffer.getvalue()).strip())
    with receipt.open('x') as f:
        json.dump(dict(study=study, pid=pid, remote=dest, sources=manifest), f, indent=2)
    print(study, pid)

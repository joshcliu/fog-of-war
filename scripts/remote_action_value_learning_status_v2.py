"""Read-only live status for versioned learning supervisors.

Historical remote_compute's reader recognizes only remote_worker.py. Verify
the exact owned script and job arguments here, without changing that reader.
"""
import argparse
import json
from pathlib import Path
import shlex
import subprocess

ROOT = Path(__file__).resolve().parents[1]
READER = r'''
from datetime import datetime,timezone
import json,pathlib,sys
root=pathlib.Path(sys.argv[1]);identity=sys.argv[2]
folder=root/'results/remote-jobs'/identity
state=json.loads((folder/'state.json').read_text());assert state['id']==identity
pid=state['pid'];present=False;command=None
allowed={str(root/'scripts/learning'/name)for name in
         ('action_value_learning_worker_v2.py',)}
try:
    command=[x.decode()for x in pathlib.Path(f'/proc/{pid}/cmdline').read_bytes().split(b'\0')if x]
    present=len(command)>=4 and command[1]in allowed and command[2:4]==['worker',identity]
except (FileNotFoundError,ProcessLookupError):pass
except PermissionError:present=None
progress=root/'results'/identity/'progress.json'
terminal=root/'results'/identity/'terminal.json'
models=[]
for arm in ('calibration','representation'):
    for fit in sorted((root/'results'/identity).glob(arm+'-*')):
        if not fit.is_dir():continue
        checkpoints=list(fit.glob('epoch-*.pt'))
        result=fit/'result.json';execution=fit/'execution.json'
        completed=json.loads(result.read_text())if result.exists()else None
        process=json.loads(execution.read_text())if execution.exists()else None
        models.append(dict(name=fit.name,checkpoints=len(checkpoints),
            completed=completed is not None,
            seconds=completed.get('seconds')if completed else None,
            device=completed.get('device')if completed else None,
            execution=process,
            latestCheckpointAt=datetime.fromtimestamp(max(p.stat().st_mtime for p in checkpoints),
                timezone.utc).isoformat()if checkpoints else None))
failures=[]
for path in sorted((root/'results'/identity).glob('*/game/audit-failure.json')):
    stderr=path.parent.parent/'stderr.txt'
    clocks=[]
    replay=json.loads((path.parent/'replay.json').read_text())
    spec=json.loads((path.parent/'spec.json').read_text())
    for name in ('candidate','opponent'):
        rows=path.parent/(name+'-metrics.jsonl')
        if not rows.exists():continue
        for line in rows.read_text().splitlines():
            row=json.loads(line)
            if 'publicPrior'not in row:continue
            feature=row['publicPrior']['features'];index=int(feature['side']=='black')
            actual=replay['frames'][row['ply']]['clocks'][index]
            if actual!=feature['clock']:
                clocks.append(dict(actor=name,ply=row['ply'],referee=actual,wire=row['inputClockSeconds'],feature=feature['clock']))
    failures.append(dict(path=str(path),error=json.loads(path.read_text()),clockDifferences=clocks[:2],stderr=stderr.read_text()[-6000:]if stderr.exists()else None))
print(json.dumps(dict(checkedAt=datetime.now(timezone.utc).isoformat(),state=state,
    processPresent=present,verifiedCommand=command if present else None,auditFailures=failures,
    models=models,
    progress=json.loads(progress.read_text())if progress.exists()else None,
    terminal=json.loads(terminal.read_text())if terminal.exists()else None),indent=2))
'''


def main():
    parser = argparse.ArgumentParser(); parser.add_argument('--id', required=True)
    args = parser.parse_args()
    assert args.id and all(c.isalnum() or c in '-_' for c in args.id)
    config = json.loads((ROOT / '.remote-compute.json').read_text())
    if not Path(config['controlSocket']).exists():
        raise SystemExit('Authenticated SSH session unavailable; remote status is unverified.')
    ssh = ['ssh', '-F', config['sshConfig'], '-S', config['controlSocket'],
           '-o', 'BatchMode=yes', '-o', 'ProxyCommand=false']
    subprocess.run([*ssh, '-O', 'check', config['host']], check=True, timeout=10)
    python = str(Path(config['root']) / '.venv-attacker-v1/bin/python')
    subprocess.run([*ssh, config['host'], shlex.join([python, '-c', READER, config['root'], args.id])],
                   check=True, timeout=30)


if __name__ == '__main__':
    main()

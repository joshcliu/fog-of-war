"""Compact, read-only status for the exact inventory-learning supervisor."""
import argparse
import json
from pathlib import Path
import shlex
import subprocess

ROOT = Path(__file__).resolve().parents[1]
READER = r'''
from datetime import datetime, timezone
import json, os, pathlib, sys
root=pathlib.Path(sys.argv[1]);identity=sys.argv[2]
folder=root/'results/remote-jobs'/identity
state=json.loads((folder/'state.json').read_text());assert state['id']==identity
pid=state['pid'];present=False;command=None
try:
    proc=pathlib.Path(f'/proc/{pid}')
    command=[x.decode() for x in (proc/'cmdline').read_bytes().split(b'\0') if x]
    present=(proc.stat().st_uid==os.getuid() and len(command)>=4
        and command[1]==str(root/'scripts/learning/optimization_learning_worker.py') and command[2:4]==['worker',identity])
except (FileNotFoundError,ProcessLookupError): pass
except PermissionError: present=None
out=root/'results'/identity
def read(name):
    p=out/name
    return json.loads(p.read_text()) if p.exists() else None
progress=read('progress.json');attempts=progress.pop('attempts',[]) if progress else []
models=[]
for arm in ('raw','budget','spatial'):
    for path in sorted(out.glob(arm+'-*')):
        if not path.is_dir():continue
        result=json.loads((path/'result.json').read_text()) if (path/'result.json').exists() else None
        models.append(dict(name=path.name,epochs=len(list(path.glob('epoch-*.pt'))),completed=result is not None,
            selectedEpoch=result['selected']['epoch'] if result else None,seconds=result['seconds'] if result else None))
print(json.dumps(dict(checkedAt=datetime.now(timezone.utc).isoformat(),state=state,processPresent=present,
    verifiedCommand=command if present else None,progress=progress,attemptsCompleted=len(attempts),
    failedAttempts=[r for r in attempts if not r['ok']],models=models,
    exports=len(list(out.glob('export-*/result.json'))),resourceAllocation=read('resource-allocation.json'),
    terminal=read('terminal.json'),failure=read('failure.json'),review=read('review/result.json')),indent=2))
'''


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--id', required=True)
    args = parser.parse_args()
    assert args.id and all(c.isalnum() or c in '-_' for c in args.id)
    config = json.loads((ROOT / '.remote-compute.json').read_text())
    if not Path(config['controlSocket']).exists():
        raise SystemExit('Authenticated SSH session unavailable; remote status unverified.')
    ssh = ['ssh', '-F', config['sshConfig'], '-S', config['controlSocket'],
           '-o', 'BatchMode=yes', '-o', 'ProxyCommand=false']
    subprocess.run([*ssh, '-O', 'check', config['host']], check=True, timeout=10)
    python = str(Path(config['root']) / '.venv-attacker-v1/bin/python')
    command = [python, '-c', READER, config['root'], args.id]
    subprocess.run([*ssh, config['host'], shlex.join(command)], check=True, timeout=30)


if __name__ == '__main__':
    main()

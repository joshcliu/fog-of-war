"""Inspect the exact Sketch5 supervisor and four fit processes using the existing socket."""
import argparse
import json
from pathlib import Path
import shlex
import subprocess

ROOT = Path(__file__).resolve().parents[1]
REMOTE = """
import json, os, pathlib, sys
from datetime import datetime, timezone
root=pathlib.Path(sys.argv[1]); ident=sys.argv[2]
folder=root/'results'/ident; job=root/'results/remote-jobs'/ident
def read(p):
    return json.loads(p.read_text()) if p.exists() else None
state=read(job/'state.json')
def args(pid):
    try:
        p=pathlib.Path('/proc')/str(pid)
        if p.stat().st_uid!=os.getuid():return []
        return [s.decode() for s in (p/'cmdline').read_bytes().split(b'\\0') if s]
    except (OSError, UnicodeError):
        return []
pid=state['pid'] if state else None
cmd=args(pid) if pid else []
expected=[str(root/'scripts/learning/private_reveal_worker.py'),'worker',ident]
present=bool(len(cmd)>3 and cmd[1:4]==expected)
plan=root/'benchmarks/plans'/(ident+'.json')
workers={}
for w in read(plan)['workers']:
    name=f"{w['arm']}-{w['seed']}"
    workers[name]={'epochs':len(list((folder/name).glob('epoch-*.json'))),'pid':None}
for p in pathlib.Path('/proc').iterdir():
    if not p.name.isdigit():continue
    c=args(p.name)
    if 'benchmarks/private_teacher/reveal_fit.py' in c and str(plan) in c and '--seed' in c and '--arm' in c:
        key=c[c.index('--arm')+1]+'-'+c[c.index('--seed')+1]
        workers[key]['pid']=int(p.name)
print(json.dumps(dict(checkedAt=datetime.now(timezone.utc).isoformat(),state=state,supervisorPresent=present,workers=workers,terminal=read(folder/'terminal.json'))))
"""

if __name__ == '__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--id',required=True)
    args=parser.parse_args()
    assert all(c.isalnum() or c in '-_' for c in args.id)
    config=json.loads((ROOT/'.remote-compute.json').read_text())
    if not Path(config['controlSocket']).exists():
        raise SystemExit('Authenticated Sketch5 control socket unavailable')
    ssh=['ssh','-F',config['sshConfig'],'-S',config['controlSocket'],'-o','BatchMode=yes','-o','ProxyCommand=false']
    subprocess.run([*ssh,'-O','check',config['host']],check=True,timeout=10)
    subprocess.run([*ssh,config['host'],shlex.join(['python3','-c',REMOTE,config['root'],args.id])],check=True,timeout=30)

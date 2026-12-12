"""Read only the exact private-teacher supervisor and collection summaries."""
import argparse,json,shlex,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
READER=r'''
from datetime import datetime,timezone
import json,os,pathlib,sys
root=pathlib.Path(sys.argv[1]);identity=sys.argv[2]
folder=root/'results/remote-jobs'/identity
state=json.loads((folder/'state.json').read_text());assert state['id']==identity
pid=state['pid'];present=False;command=None
try:
 p=pathlib.Path(f'/proc/{pid}');command=[x.decode() for x in (p/'cmdline').read_bytes().split(b'\0') if x]
 present=p.stat().st_uid==os.getuid() and len(command)>=4 and command[1]==str(root/'scripts/learning/private_teacher_fit_worker.py') and command[2:4]==['worker',identity]
except (FileNotFoundError,ProcessLookupError):pass
except PermissionError:present=None
out=root/'results'/identity
def read(name):
 p=out/name
 if not p.exists():return None
 try:return json.loads(p.read_text())
 except json.JSONDecodeError:return dict(observationIncomplete=True)
games=[]
for p in sorted(out.glob('collection/*/game/summary.json')):
 games.append(json.loads(p.read_text()))
counts={}
for g in games:
 key=g['stage']+':'+g['opponent'];c=counts.setdefault(key,dict(games=0,points=0.,failures=0))
 c['games']+=1;c['points']+=g['score'] or 0.;c['failures']+=bool(g['failure'])
print(json.dumps(dict(checkedAt=datetime.now(timezone.utc).isoformat(),state=state,processPresent=present,
 verifiedCommand=command if present else None,progress=read('progress.json'),offlineGate=read('offline-gate.json'),fits=read('fits.json'),samplingGate=read('sampling-gate.json'),
 unchangedReleaseGameCounts=counts,portable=read('portable/review.json'),
 fitSteps={p.parent.name:max(int(x.stem.split('-')[1]) for x in p.parent.glob('step-*.json')) for p in out.glob('*/step-00128.json')},gate=read('gate.json'),
 collection=read('collection.json'),qualification=read('qualification.json'),gameProgress={p.parent.name:json.loads(p.read_text()) for p in out.glob('game-*/progress.json')},terminal=read('terminal.json'),failure=read('failure.json'),independentReview=read('review.json'),fitResults={p.parent.name:json.loads(p.read_text()) for p in out.glob('fit-*/result.json')},fitEpochs={str(p.name):len(list(p.glob('epoch-*.json'))) for p in out.glob('fit-*') if p.is_dir() and not p.name.startswith('fit-execution')}),indent=2))
'''
def main():
 p=argparse.ArgumentParser();p.add_argument('--id',required=True);a=p.parse_args()
 assert a.id and all(c.isalnum() or c in '-_' for c in a.id)
 cfg=json.loads((ROOT/'.remote-compute.json').read_text())
 if not Path(cfg['controlSocket']).exists():raise SystemExit('Authenticated SSH unavailable; remote status unverified.')
 ssh=['ssh','-F',cfg['sshConfig'],'-S',cfg['controlSocket'],'-o','BatchMode=yes','-o','ProxyCommand=false']
 subprocess.run([*ssh,'-O','check',cfg['host']],check=True,timeout=10)
 cmd=[str(Path(cfg['root'])/'.venv-attacker-v1/bin/python'),'-c',READER,cfg['root'],a.id]
 subprocess.run([*ssh,cfg['host'],shlex.join(cmd)],check=True,timeout=30)
if __name__=='__main__':main()

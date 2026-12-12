"""Read-only, immutable snapshots for current direct-folder parallel studies."""
import argparse
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import shlex
import subprocess
import uuid

ROOT=Path(__file__).resolve().parents[1]
READER=r'''
import hashlib,json,pathlib,sys
from datetime import datetime,timezone
root=pathlib.Path(sys.argv[1]).resolve();identity=sys.argv[2];stage=sys.argv[3];limit=int(sys.argv[4])
assert identity and all(c.isalnum()or c in '-_'for c in identity)
assert stage in ('safety','screen')and 1<=limit<=8
def stable(p):
 p=p.resolve();assert p.is_relative_to(root)
 before=p.stat();data=p.read_bytes();after=p.stat()
 assert (before.st_size,before.st_mtime_ns)==(after.st_size,after.st_mtime_ns)
 return data
state=json.loads(stable(root/'results/remote-jobs'/identity/'state.json'))
command=state['command'];planpath=root/command[command.index('--plan')+1]
planbytes=stable(planpath);plan=json.loads(planbytes);assert plan['id']==identity
study=root/plan['output'];closed=[]
for spec in plan[stage]:
 folder=study/spec['id'];execution=folder/'execution.json'
 if not execution.exists():continue
 ex=json.loads(stable(execution))
 if ex.get('returncode')!=0 or ex.get('error'):continue
 assert json.loads(stable(folder/'game/audit.json'))['passed']
 summary=json.loads(stable(folder/'game/summary.json'))
 assert summary['id']==spec['id'] and summary['failure']is None
 closed.append((execution.stat().st_mtime_ns,folder,summary))
closed.sort(key=lambda r:(r[0],r[1].name));selected=closed[-limit:];files={};hashes={};total=0
for mtime,folder,summary in selected:
 for p in [folder/'execution.json',folder/'command.json',*sorted((folder/'game').glob('*.json')),*sorted((folder/'game').glob('*.jsonl'))]:
  data=stable(p);total+=len(data);assert total<=32*1024**2
  name=str(p.relative_to(study));files[name]=data.decode();hashes[name]=hashlib.sha256(data).hexdigest()
print(json.dumps(dict(id=identity,stage=stage,capturedAt=datetime.now(timezone.utc).isoformat(),
 sourceStudy=plan['output'],planSha256=hashlib.sha256(planbytes).hexdigest(),
 completedSuccessfulGamesObserved=len(closed),selected=[s for _,_,s in selected],
 selection='Most recently closed successful games, without outcome filtering; length-biased partial sample',
 integrityOnly=True,strengthEvidence=False,totalBytes=total,sha256=hashes,files=files)))
'''


def main():
    p=argparse.ArgumentParser();p.add_argument('--id',required=True)
    p.add_argument('--stage',choices=['safety','screen'],required=True);p.add_argument('--limit',type=int,default=4)
    a=p.parse_args();assert all(c.isalnum()or c in '-_'for c in a.id)and 1<=a.limit<=8
    config=json.loads((ROOT/'.remote-compute.json').read_text())
    assert Path(config['controlSocket']).exists(),'Authenticated socket unavailable; job status unverified'
    ssh=['ssh','-F',config['sshConfig'],'-S',config['controlSocket'],'-o','BatchMode=yes','-o','ProxyCommand=false']
    subprocess.run([*ssh,'-O','check',config['host']],check=True,timeout=10)
    result=subprocess.run([*ssh,config['host'],shlex.join(['python3','-c',READER,config['root'],a.id,a.stage,str(a.limit)])],
        check=True,timeout=60,capture_output=True,text=True)
    payload=json.loads(result.stdout);assert payload['id']==a.id and payload['integrityOnly']
    plan=ROOT/'benchmarks/plans'/(a.id+'.json');assert hashlib.sha256(plan.read_bytes()).hexdigest()==payload['planSha256']
    prepared={}
    assert set(payload['files'])==set(payload['sha256'])
    for name,content in payload['files'].items():
        path=Path(name);assert not path.is_absolute()and'..'not in path.parts and path.parts[0].startswith(a.stage+'-')
        data=content.encode();assert hashlib.sha256(data).hexdigest()==payload['sha256'][name]
        prepared[path]=data
    assert sum(map(len,prepared.values()))==payload['totalBytes']<=32*1024**2
    out=ROOT/'results/live-snapshots'/a.id/(datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+uuid.uuid4().hex[:8])
    out.mkdir(parents=True,exist_ok=False)
    for path,data in prepared.items():
        target=out/path;target.parent.mkdir(parents=True,exist_ok=True)
        with target.open('xb')as stream:stream.write(data)
    payload.pop('files')
    with (out/'manifest.json').open('x')as stream:json.dump(payload,stream,indent=2);stream.write('\n')
    print(json.dumps(dict(snapshot=str(out.relative_to(ROOT)),closed=payload['completedSuccessfulGamesObserved'],
        selected=len(payload['selected']),integrityOnly=True),indent=2))


if __name__=='__main__':main()

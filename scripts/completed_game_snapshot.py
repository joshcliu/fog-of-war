"""Read-only remote snapshots of closed game files, separate from canonical fetches."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import uuid


REMOTE_READER = r'''
import hashlib,json,pathlib,sys
from datetime import datetime,timezone
root=pathlib.Path(sys.argv[1]).resolve(); job=sys.argv[2]; limit=int(sys.argv[3])
stage=sys.argv[4] if len(sys.argv)>4 else 'screen';assert stage in ('smoke','safety','screen','confirmation')
integrity=stage in ('smoke','confirmation') or (len(sys.argv)>5 and sys.argv[5]=='integrity')
assert 1<=limit<=8 and job and all(c.isalnum() or c in '-_' for c in job)
def read(path):
 path=path.resolve()
 assert path.is_relative_to(root), 'Path outside workspace'
 before=path.stat();data=path.read_bytes();after=path.stat()
 assert (before.st_size,before.st_mtime_ns)==(after.st_size,after.st_mtime_ns), 'File changed while reading'
 return data
state=json.loads(read(root/'results/remote-jobs'/job/'state.json'))
command=state['command'];plan_arg=command[command.index('--plan')+1]
plan_path=(root/plan_arg).resolve();assert plan_path.is_relative_to(root/'benchmarks/plans')
plan=json.loads(read(plan_path));assert plan['id']==job
study=(root/plan['output']).resolve();assert study.is_relative_to(root/'results')
closed=[];completion_times={}
for folder in sorted((study/'matches').glob(stage+'-*')):
 execution_path=folder/'execution.json'
 if not execution_path.is_file():continue
 execution=json.loads(read(execution_path))
 # A zero child exit is published only after its processes and logs close.
 # Failed attempts remain in the canonical study; this view cannot score it.
 if execution.get('returncode')!=0 or execution.get('error'):continue
 data=json.loads(read(folder/'game/summary.json'));assert len(data['games'])==1
 game=data['games'][0];audit=json.loads(read(folder/'game/audit.json'))
 assert not game['failure'] and game['result']!='*'
 assert not any(audit.get(k) for k in ('candidateForfeits','opponentForfeits','clockAnomalies','overshoots','memoryViolations','missingMetrics','guardContractFailures','protocolErrors'))
 assert audit.get('passed',True), 'Closed game failed its audit'
 replay=folder/'game'/game['replay'];assert replay.resolve().parent==(folder/'game').resolve()
 completion_times[folder]=execution_path.stat().st_mtime_ns
 closed.append((folder,game,replay))
selected=[]
def add(row):
 if row not in selected and len(selected)<limit:selected.append(row)
# Confirmation is an outcome-blind recent window for integrity auditing only.
# Other stages retain their historical diagnostic sample. Neither is a score.
if integrity:
 # Opponent folders sort by opponent name, not by finish order. Rank closed
 # execution records by their publication time so new auxiliary games cannot
 # be hidden behind lexicographically later parent games. Preserve old snapshots.
 closed.sort(key=lambda row:(completion_times[row[0]],row[0].name))
 for row in closed[-limit:]:add(row)
else:
 for row in [r for r in closed if r[1]['score']==0][-2:]:add(row)
 for color in ('white','black'):
  for row in [r for r in closed if r[1]['score']==1 and r[1]['color']==color][:1]:add(row)
 for row in [r for r in closed if r[1]['score']==.5][-1:]:add(row)
 for row in reversed(closed):add(row)
files={};hashes={};total=0;records=[]
for folder,game,replay in selected:
 paths=[folder/'execution.json',folder/'game/summary.json',folder/'game/audit.json',folder/'game/commands.json',replay]
 if integrity:
  paths.append(folder/'command.json')
  paths.extend(sorted((folder/'game').glob('*metrics*.jsonl')))
 for path in paths:
  data=read(path);total+=len(data);assert total<=32*1024*1024,'Snapshot exceeds32MiB'
  name=str(path.relative_to(study));files[name]=data.decode('utf-8');hashes[name]=hashlib.sha256(data).hexdigest()
 record={k:game[k] for k in ('seed','color','score','result','reason','plies','opponent') if k in game}
 if integrity:record['closedExecutionMtimeNs']=completion_times[folder]
 records.append(record)
print(json.dumps(dict(job=job,stage=stage,capturedAt=datetime.now(timezone.utc).isoformat(),
 sourceStudy=str(study.relative_to(root)),sourcePlan=str(plan_path.relative_to(root)),
 sourcePlanSha256=hashlib.sha256(read(plan_path)).hexdigest(),
 policy='Only closed successful per-game records; no live aggregate/progress file and no canonical overwrite.',
 selection='Recent closed games without outcome filtering' if integrity else 'Historical diagnostic sample',
 selectionOrder='execution.json publication mtime_ns, folder name as tie-breaker' if integrity else 'historical diagnostic selection',
 useRestriction='Integrity audit only; do not use decisions for feature tuning' if integrity else None,
 strengthEvidence=False,completedSuccessfulGamesObserved=len(closed),selectedGames=records,
 totalBytes=total,files=files,sha256=hashes)))
'''


def save_snapshot(root: Path, payload: dict):
    """Create an immutable new directory; validate every path and original-byte hash."""
    job = payload['job']
    if not job or not all(c.isalnum() or c in '-_' for c in job):
        raise ValueError('Invalid job id')
    stage = payload.get('stage', 'screen')
    if stage not in ('smoke', 'safety', 'screen', 'confirmation'):
        raise ValueError('Invalid snapshot stage')
    require_names = set(payload['files']) == set(payload['sha256'])
    if not require_names or payload['totalBytes'] > 32 * 1024 * 1024:
        raise ValueError('Invalid snapshot manifest')
    prepared = {}
    for name, content in payload['files'].items():
        relative = Path(name)
        if relative.is_absolute() or '..' in relative.parts or not name.startswith('matches/'+stage+'-'):
            raise ValueError('Invalid snapshot path')
        data = content.encode('utf-8')
        if hashlib.sha256(data).hexdigest() != payload['sha256'][name]:
            raise ValueError('Snapshot digest mismatch: ' + name)
        prepared[relative] = data
    if sum(map(len, prepared.values())) != payload['totalBytes']:
        raise ValueError('Snapshot size mismatch')
    name = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ') + '-' + uuid.uuid4().hex[:8]
    out = root / 'results/live-snapshots' / job / name
    out.mkdir(parents=True, exist_ok=False)
    for relative, data in prepared.items():
        path = out / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open('xb') as target:
            target.write(data)
    manifest = {key: value for key, value in payload.items() if key != 'files'}
    with (out / 'manifest.json').open('x') as target:
        json.dump(manifest, target, indent=2)
        target.write('\n')
    return out

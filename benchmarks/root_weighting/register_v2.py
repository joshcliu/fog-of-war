"""Manifest-only repair before any dispatch: remove unused local fixture aliases."""
from datetime import datetime,timezone
import hashlib,json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
def read(p):return json.loads((ROOT/p).read_text())
def sha(p):return hashlib.sha256((ROOT/p).read_bytes()).hexdigest()
def save(p,v):
    with (ROOT/p).open('x') as f:json.dump(v,f,indent=2);f.write('\n')

old='sketch5-root-weighting-qualification-2026-11-13-v1'
new='sketch5-root-weighting-qualification-2026-11-13-v2'
parent=read('benchmarks/plans/'+old+'.json');now=datetime.now(timezone.utc).isoformat()
removed=set();child_paths=[]
for key in ('portablePlan','collectionPlan','analysisPlan'):
    child=read(parent[key]);previous=parent[key];following=previous.replace(old,new)
    child.update(id=child['id'].replace(old,new),output=child['output'].replace(old,new),registeredAt=now)
    if 'gameFolders' in child:child['gameFolders']=[p.replace(old,new) for p in child['gameFolders']]
    unused=[p for p in child['hashes'] if p.startswith('results/local-inventory-learning-qualification-2026-11-13-v1/') and p.endswith('.npz')]
    assert not any(row['path'] in unused for row in child.get('streams',[]))
    for p in unused:removed.add(p);del child['hashes'][p]
    save(following,child);child_paths.append(following)
    del parent['hashes'][previous];parent[key]=following;parent['hashes'][following]=sha(following)
for p in removed:parent['hashes'].pop(p,None)
failure='results/root-weighting-preparation-2026-11-13/v1-upload-policy-failure.json'
save(failure,dict(checkedAt=now,protocol='benchmarks/plans/'+old+'.json',reason='Unused inherited local NPZ aliases are excluded by upload policy.',
                 removedUnusedPins=sorted(removed),remoteJobLaunched=False,modelInferenceRun=False,gamesRun=False,seedsConsumed=False,
                 amendment='V2 removes only unused alias pins and changes output identity. Same models, games, seeds, gates, resources and runner.'))
parent.update(id=new,output=parent['output'].replace(old,new),registeredAt=now,
              supersedesUnlaunchedProtocol='benchmarks/plans/'+old+'.json',manifestOnlyAmendment=failure)
for p in (failure,'benchmarks/root_weighting/register_v2.py'):parent['hashes'][p]=sha(p)
path='benchmarks/plans/'+new+'.json';save(path,parent)
print(json.dumps(dict(protocol=path,unusedPinsRemoved=len(removed),sourcePins=len(parent['hashes']),unchangedSeeds=True),indent=2))

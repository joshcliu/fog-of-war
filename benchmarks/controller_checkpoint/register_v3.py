"""Freeze outcome-blind inputs and exact implementation before execution."""
import ast
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
def sha(p):return hashlib.sha256((ROOT/p).read_bytes()).hexdigest()
def read(p):return json.loads((ROOT/p).read_text())

def main():
    inventory_path='results/sketch5-public-policy-foundation-2026-11-12-v1/inventory.json'
    inventory=read(inventory_path);excluded={g['group'] for g in inventory['games'] if g['teachers']}
    for p in (ROOT/'benchmarks/plans').glob('*.json'):
        obj=json.loads(p.read_text())
        if isinstance(obj,dict):
            for c in obj.get('cases',[]):
                if isinstance(c,dict) and c.get('group'):excluded.add(c['group'])
    seed=98130000
    ordered=sorted(inventory['games'],key=lambda g:hashlib.sha256((str(seed)+':'+g['id']).encode()).hexdigest())
    cases=[]
    for i,ply in enumerate((24,25,40,41,60,61)):
        g=next(g for g in ordered if g['group'] not in excluded and g['plies']>ply)
        excluded.add(g['group']);cases.append(dict(id=g['id'],replay=g['path'],sha256=g['sha256'],group=g['group'],
            ply=ply,side='black' if ply%2 else 'white',seed=seed+i+1))
    identity='sketch5-controller-checkpoint-2026-11-12-v3';protocol='docs/controller-checkpoint-work-2026-11-12-v3.md'
    parent=read('benchmarks/plans/sketch5-public-prior-foundation-2026-11-12-v2.json')
    paths={protocol,'docs/controller-checkpoint-foundation-2026-11-12.md','docs/controller-checkpoint-repair-2026-11-12-v2.md',inventory_path,'scripts/remote_controller_checkpoint_v3.py','scripts/remote_controller_checkpoint_status_v3.py',
        'scripts/learning/controller_checkpoint_worker_v3.py','scripts/remote_worker.py','scripts/learning/process_tree.py',
        'benchmarks/misty_thp/launch.py',*(c['replay'] for c in cases)}
    paths.update(str(p.relative_to(ROOT)) for p in (ROOT/'benchmarks/controller_checkpoint').glob('*') if p.is_file())
    pending=list(paths);seen=set()
    while pending:
        name=pending.pop()
        if name in seen:continue
        seen.add(name);p=ROOT/name
        if p.suffix!='.py':continue
        for node in ast.walk(ast.parse(p.read_text())):
            mods=[]
            if isinstance(node,ast.Import):mods=[a.name for a in node.names]
            elif isinstance(node,ast.ImportFrom) and node.module:mods=[node.module,*[node.module+'.'+a.name for a in node.names]]
            for module in mods:
                rel=Path(*module.split('.')).with_suffix('.py')
                for folder in (ROOT,ROOT/'benchmarks',ROOT/'vendor/mit-starter'):
                    file=folder/rel
                    if file.is_file():
                        dep=str(file.relative_to(ROOT));paths.add(dep)
                        if dep not in seen:pending.append(dep)
                        break
    archive=parent['archive'];manifest=parent['payload']+'/package-manifest.json'
    plan=dict(id=identity,status='registered',registeredAt=datetime.now(timezone.utc).isoformat(),
        runner='benchmarks/controller_checkpoint/study_v3.py',protocol=protocol,output='results/'+identity,
        nativeBuild='.build/private-checkpoint-linux-20261112-v1',archive=archive,payload=parent['payload'],
        python=parent['python'],rustBase=parent['rustBase'],resourceProfile='learning-rss-v1',
        cases=cases,seed=seed,followupDecisions=2,iterations=128,decisionSeconds=20.,restoreSeconds=120.,caseSeconds=900,wallSeconds=3600,
        resources=dict(maximumWorkers=6,logicalCpusPerLane=4,reserveGiB=32,rssGateGiB=8,workerRssGiB=8,
            placementSampleSeconds=2,startupSlots=2),
        hashes={p:sha(p) for p in sorted(paths)},remoteHashes={archive:sha(archive),manifest:sha(manifest),
            **read('results/sketch5-private-checkpoint-2026-11-12-v1/build-manifest.json')['hashes']},
        automaticTraining=False,automaticGames=False,strengthEvidence=False,defaultChanged=False)
    path=ROOT/'benchmarks/plans'/(identity+'.json')
    with path.open('x') as f:json.dump(plan,f,indent=2);f.write('\n')
    print(json.dumps(dict(plan=str(path.relative_to(ROOT)),pins=len(paths),cases=cases),indent=2))

if __name__=='__main__':main()

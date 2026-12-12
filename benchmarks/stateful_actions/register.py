"""Freeze an on-policy collection before any source episode or rollout runs."""
import ast
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
def read(p):return json.loads((ROOT/p).read_text())
def sha(p):return hashlib.sha256((ROOT/p).read_bytes()).hexdigest()

def main():
    identity='sketch5-stateful-actions-2026-11-12-v1';protocol='docs/stateful-action-continuations-2026-11-12.md'
    parent=read('benchmarks/plans/sketch5-controller-checkpoint-2026-11-12-v3.json')
    cases=[dict(index=i,targetPly=ply,seeds=[98210001+10*i,98210002+10*i],
        rolloutSeeds=[98250000+100*i+10*j for j in range(8)])
        for i,ply in enumerate((16,17,24,25,32,33,40,41,48,49,56,57))]
    paths={protocol,'scripts/remote_stateful_actions.py','scripts/remote_stateful_actions_status.py',
        'scripts/learning/stateful_actions_worker.py','scripts/remote_worker.py','scripts/learning/process_tree.py',
        'benchmarks/misty_thp/launch.py'}
    paths.update(str(p.relative_to(ROOT)) for p in (ROOT/'benchmarks/stateful_actions').glob('*.py'))
    pending=list(paths);seen=set()
    while pending:
        name=pending.pop()
        if name in seen:continue
        seen.add(name);p=ROOT/name
        if p.suffix!='.py':continue
        for node in ast.walk(ast.parse(p.read_text())):
            modules=[]
            if isinstance(node,ast.Import):modules=[a.name for a in node.names]
            elif isinstance(node,ast.ImportFrom) and node.module:modules=[node.module,*[node.module+'.'+a.name for a in node.names]]
            for module in modules:
                relative=Path(*module.split('.')).with_suffix('.py')
                for base in (ROOT,ROOT/'benchmarks',ROOT/'vendor/mit-starter'):
                    file=base/relative
                    if file.is_file():
                        dep=str(file.relative_to(ROOT));paths.add(dep)
                        if dep not in seen:pending.append(dep)
                        break
    plan=dict(id=identity,status='registered',registeredAt=datetime.now(timezone.utc).isoformat(),
        runner='benchmarks/stateful_actions/study.py',protocol=protocol,output='results/'+identity,
        nativeBuild=parent['nativeBuild'],payload=parent['payload'],python=parent['python'],resourceProfile='learning-rss-v1',
        cases=cases,maximumParents=8,repeats=8,iterations=128,decisionSeconds=20.,restoreSeconds=120.,maximumAbsolutePly=256,
        parentSeconds=1800,rolloutSeconds=1800,wallSeconds=14400,
        resources=dict(maximumWorkers=32,logicalCpusPerLane=4,reserveGiB=32,rssGateGiB=1,workerRssGiB=8,placementSampleSeconds=2,startupSlots=2),
        hashes={p:sha(p) for p in sorted(paths)},remoteHashes=parent['remoteHashes'],
        automaticTraining=False,automaticStrengthGames=False,competitiveClock=False,strengthEvidence=False,defaultChanged=False)
    path=ROOT/'benchmarks/plans'/(identity+'.json')
    with path.open('x') as f:json.dump(plan,f,indent=2);f.write('\n')
    print(json.dumps(dict(plan=str(path.relative_to(ROOT)),pins=len(paths),parents=len(cases),maximumContinuations=128)))

if __name__=='__main__':main()

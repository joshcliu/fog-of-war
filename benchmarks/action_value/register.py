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
    identity='sketch5-action-value-corpus-2026-11-12-v1';protocol='docs/action-value-corpus-2026-11-12.md'
    parent=read('benchmarks/plans/sketch5-controller-checkpoint-2026-11-12-v3.json')
    targets=(24,25,32,33,40,41,48,49,56,57,64,65)
    cases=[dict(index=i,targetPly=targets[i%len(targets)],seeds=[98310001+10*i,98310002+10*i],
        rolloutSeeds=[98350000+100*i+10*j for j in range(4)],
        split='train' if i<512 else 'validation' if i<640 else 'test') for i in range(768)]
    teacher=read('results/sketch5-public-policy-model-2026-11-12-v1/selected-before-test.json')['checkpoints']['current-95110001']
    development=[f'results/sketch5-stateful-actions-2026-11-12-v1/parent-{i:02d}/parent.json' for i in range(8)]
    remote=dict(parent['remoteHashes']);remote.update({p:sha(p) for p in development})
    remote[teacher['checkpoint']]=teacher['sha256']
    assert sha(teacher['checkpoint'])==teacher['sha256']
    paths={protocol,'scripts/remote_action_value.py','scripts/remote_action_value_status.py',
        'scripts/learning/action_value_worker.py','scripts/remote_worker.py','scripts/learning/process_tree.py',
        'benchmarks/misty_thp/launch.py'}
    paths.update(str(p.relative_to(ROOT)) for p in (ROOT/'benchmarks/action_value').glob('*.py'))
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
        runner='benchmarks/action_value/study.py',protocol=protocol,output='results/'+identity,
        nativeBuild=parent['nativeBuild'],payload=parent['payload'],python=parent['python'],resourceProfile='learning-rss-v1',
        learningPython='.venv-attacker-v1/bin/python',developmentParents=development,
        learning=dict(teacher=teacher,seeds=[98390001,98390002],contractSeed=98380001,bootstrapSeed=98399001,
            epochs=100,batchParents=64,learningRate=.001,weightDecay=.01,gradientCap=1.,
            arms=['calibration','representation'],censoringLimit=.02,requiredBrierRatio=.97,requiredScoreGain=.03,
            latencySingleP95Milliseconds=10,latencyBatch32P95Milliseconds=50),
        minimumGroups=dict(train=192,validation=48,test=48),
        cases=cases,maximumParents=768,repeats=4,iterations=128,decisionSeconds=20.,restoreSeconds=120.,maximumAbsolutePly=256,
        parentSeconds=1800,rolloutSeconds=1800,wallSeconds=14400,
        resources=dict(maximumWorkers=64,logicalCpusPerLane=4,reserveGiB=32,rssGateGiB=4,workerRssGiB=8,placementSampleSeconds=2,startupSlots=2,aggregateRssGiB=160,diskReserveGiB=12),
        hashes={p:sha(p) for p in sorted(paths)},remoteHashes=remote,
        automaticTraining=False,automaticStrengthGames=False,competitiveClock=False,strengthEvidence=False,defaultChanged=False)
    path=ROOT/'benchmarks/plans'/(identity+'.json')
    with path.open('x') as f:json.dump(plan,f,indent=2);f.write('\n')
    print(json.dumps(dict(plan=str(path.relative_to(ROOT)),pins=len(paths),parents=len(cases),maximumContinuations=6144)))

if __name__=='__main__':main()

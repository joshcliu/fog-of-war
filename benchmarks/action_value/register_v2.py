"""Register a fresh corpus after the independent capacity-collector qualification."""
import ast
from copy import deepcopy
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
def read(p):return json.loads((ROOT/p).read_text())
def sha(p):return hashlib.sha256((ROOT/p).read_bytes()).hexdigest()

def main():
    old=read('benchmarks/plans/sketch5-action-value-corpus-2026-11-12-v1.json');plan=deepcopy(old)
    identity='sketch5-action-value-corpus-2026-11-12-v2'
    qualification='benchmarks/plans/sketch5-action-value-capacity-2026-11-12-v2.json'
    q=read(qualification);review=q['output']+'/review.json'
    assert read(review)['passed'] and not read(q['output']+'/terminal.json')['failed']
    assert read('results/action-value-capacity-review-2026-11-12-v2.json')['passed']
    plan.update(id=identity,registeredAt=datetime.now(timezone.utc).isoformat(),
        runner='benchmarks/action_value/study_v2.py',protocol='docs/action-value-corpus-v2-2026-11-12.md',
        output='results/'+identity,qualificationPlan=qualification,qualificationReview=review,
        priorFailedCorpus=old['output'],boundedWork=True,treeNodeLimit=8192)
    for i,c in enumerate(plan['cases']):
        c['seeds']=[99010001+10*i,99010002+10*i]
        c['rolloutSeeds']=[99200000+100*i+10*j for j in range(4)]
    plan['learning'].update(seeds=[99490001,99490002],contractSeed=99480001,bootstrapSeed=99499001)
    paths=set(old['hashes'])|{
        plan['protocol'],qualification,'benchmarks/action_value/register_v2.py',plan['runner'],
        'benchmarks/action_value/worker_v2.py','benchmarks/action_value/audit_evidence_v2.py',
        'benchmarks/action_value/audit_case_v2.py','benchmarks/action_value/audit_v2.py',
        'benchmarks/action_value/capacity_audit_contracts.py','benchmarks/action_value/capacity_client.py',
        'benchmarks/action_value/capacity_actor.py','benchmarks/action_value/capacity_completion.py',
        'scripts/remote_action_value_v2.py','scripts/remote_action_value_status_v2.py',
        'scripts/learning/action_value_worker_v2.py'}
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
    plan['hashes']={p:sha(p) for p in sorted(paths)}
    for p in (ROOT/q['output']).rglob('*'):
        if p.is_file():plan['remoteHashes'][str(p.relative_to(ROOT))]=sha(p)
    # Local source closure takes ownership of identical remote prerequisites.
    for n,h in plan['hashes'].items():
        if n in plan['remoteHashes']:assert plan['remoteHashes'].pop(n)==h,n
    for n in ('benchmarks/action_value/capacity_actor.py','benchmarks/action_value/capacity_client.py',
              'benchmarks/action_value/capacity_completion.py'):
        assert plan['hashes'][n]==q['hashes'][n]
    destination=ROOT/'benchmarks/plans'/f'{identity}.json'
    with destination.open('x')as f:json.dump(plan,f,indent=2);f.write('\n')
    print(json.dumps(dict(plan=str(destination.relative_to(ROOT)),parents=len(plan['cases']),
        maximumContinuations=6144,sourcePins=len(plan['hashes']),remotePins=len(plan['remoteHashes']))))

if __name__=='__main__':main()

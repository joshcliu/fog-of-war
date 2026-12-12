"""Outcome-blind prefix selection; immutable one-shot protocol registration."""
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
def read(path):return json.loads((ROOT/path).read_text())
def sha(path):return hashlib.sha256((ROOT/path).read_bytes()).hexdigest()


def main():
    identity='sketch5-public-prior-foundation-2026-11-12-v1'
    target=ROOT/'benchmarks/plans'/(identity+'.json');assert not target.exists()
    inventory_path='results/sketch5-public-policy-foundation-2026-11-12-v1/inventory.json'
    inventory=read(inventory_path);used={g['group'] for g in inventory['games'] if g['teachers']}
    candidates=sorted((g for g in inventory['games'] if g['group'] not in used),
                      key=lambda g:hashlib.sha256(('95200001:'+g['id']).encode()).hexdigest())
    cases=[];selected=set()
    for i,ply in enumerate([24,25,40,41,64,65,96,97]):
        g=next(g for g in candidates if g['group'] not in selected and g['plies']>ply)
        selected.add(g['group']);cases.append(dict(id=g['id'],replay=g['path'],group=g['group'],
            sha256=g['sha256'],ply=ply,side='white' if i%2==0 else 'black',seed=95210001+i))
    frozen=read('results/frozen-public-policy-2026-11-12-v1.json')['selectedByValidation']['checkpoints']
    models=[dict(seed=s,path=frozen[f'current-{s}']['checkpoint'],sha256=frozen[f'current-{s}']['sha256'])
            for s in (95110001,95110002)]
    names=[str(p.relative_to(ROOT)) for p in (ROOT/'benchmarks/public_prior').glob('*') if p.is_file()]
    names += ['docs/public-prior-foundation-2026-11-12.md','benchmarks/compute_slot.py',
        'benchmarks/continuation_value/study_v3.py','benchmarks/continual_search/startup_admission.py',
        'benchmarks/public_policy/learning_data.py','benchmarks/public_policy/learning_model.py',
        'benchmarks/public_policy/private_stream.py','benchmarks/misty_thp/launch.py',
        'vendor/mit-starter/uniform_random.py','scripts/learning/process_tree.py','scripts/learning/prior_worker.py',
        'scripts/remote_prior.py','scripts/remote_prior_status.py','scripts/remote_worker.py',
        'benchmarks/belief_value/data.py',inventory_path,'results/frozen-public-policy-2026-11-12-v1.json']
    names += [c['replay'] for c in cases]
    archive='results/sketch5-fogitos-v5-release-2026-11-07-v1/fogitos-v5.zip'
    remote={archive:sha(archive),**{m['path']:m['sha256'] for m in models}}
    plan=dict(id=identity,status='registered',registeredAt=datetime.now(timezone.utc).isoformat(),
        runner='benchmarks/public_prior/study.py',output='results/'+identity,
        protocol='docs/public-prior-foundation-2026-11-12.md',resourceProfile='learning-rss-v1',
        python='.build/misty-system-allocator-v1/venv/bin/python',learningPython='.venv-attacker-v1/bin/python',
        archive=archive,payload='results/sketch5-fogitos-v5-release-2026-11-07-v1/relocated',
        build='.build/public-prior-linux-20261112-v1',rustBase='.build/misty-5ba2c31-v1',
        resources=dict(maximumWorkers=8,logicalCpusPerLane=4,startupSlots=2,workerRssGiB=8,aggregateRssGiB=64),
        mixture=.25,iterations=64,contractSeed=95200002,cases=cases,models=models,wallSeconds=7200,
        hashes={name:sha(name) for name in sorted(set(names))},remoteHashes=remote,
        modelTrained=False,automaticGames=False,defaultChanged=False)
    with target.open('x') as f:json.dump(plan,f,indent=2);f.write('\n')
    print(json.dumps(dict(plan=str(target),cases=cases,sourcePins=len(plan['hashes'])),indent=2))


if __name__=='__main__':main()

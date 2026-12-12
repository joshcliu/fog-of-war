"""Freeze fresh outcome-blind public private prefixes before diagnostic execution."""
import ast
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
def read(p):return json.loads((ROOT/p).read_text())
def sha(p):return hashlib.sha256((ROOT/p).read_bytes()).hexdigest()


def main():
    inventory=read('results/sketch5-public-policy-foundation-2026-11-12-v1/inventory.json')
    excluded={g['group'] for g in inventory['games'] if g['teachers']}
    antecedents=[]
    for prefix in ('sketch5-public-prior-foundation','sketch5-guard-monotonic-games'):
        for version in (1,2):
            name=f'benchmarks/plans/{prefix}-2026-11-12-v{version}.json';antecedents.append(name)
            excluded.update(c['group'] for c in read(name)['cases'])
    ordered=sorted(inventory['games'],key=lambda g:hashlib.sha256(('95820000:'+g['id']).encode()).hexdigest())
    cases=[]
    for i,ply in enumerate((24,25,40,41,60,61,80,81)):
        game=next(g for g in ordered if g['group'] not in excluded and g['plies']>ply)
        excluded.add(game['group'])
        cases.append(dict(id=game['id'],replay=game['path'],sha256=game['sha256'],group=game['group'],
            ply=ply,side='white' if ply%2==0 else 'black',seed=95820001+i))
    identity='sketch5-readout-response-2026-11-12-v1'
    protocol='docs/readout-response-diagnostic-2026-11-12.md'
    payload='results/sketch5-fogitos-v5-release-2026-11-07-v1/relocated'
    paths={protocol,'scripts/remote_readout.py','scripts/remote_readout_status.py','scripts/learning/readout_worker.py',
        'scripts/remote_worker.py','scripts/learning/process_tree.py',
        'docs/misty-objective-trace-2026-11-04.md',*antecedents}
    paths.update(str(p.relative_to(ROOT)) for p in (ROOT/'benchmarks/readout_response').glob('*.py'))
    paths.update(c['replay'] for c in cases)
    pending=list(paths);seen=set()
    while pending:
        name=pending.pop()
        if name in seen:continue
        seen.add(name);p=ROOT/name
        if p.suffix!='.py':continue
        for node in ast.walk(ast.parse(p.read_text())):
            modules=[]
            if isinstance(node,ast.Import):modules=[a.name for a in node.names]
            elif isinstance(node,ast.ImportFrom) and node.module:
                modules=[node.module,*[node.module+'.'+a.name for a in node.names]]
            for module in modules:
                rel=Path(*module.split('.')).with_suffix('.py')
                for parent in (ROOT,ROOT/'benchmarks',ROOT/'vendor/mit-starter'):
                    f=parent/rel
                    if f.is_file():
                        dep=str(f.relative_to(ROOT));paths.add(dep)
                        if dep not in seen:pending.append(dep)
                        break
    manifest=payload+'/package-manifest.json'
    plan=dict(id=identity,status='registered',registeredAt=datetime.now(timezone.utc).isoformat(),
        runner='benchmarks/readout_response/study.py',output='results/'+identity,protocol=protocol,
        resourceProfile='learning-rss-v1',python='.build/misty-system-allocator-v1/venv/bin/python',
        payload=payload,cases=cases,seed=95820000,iterations=128,decisionSeconds=20.,restoreSeconds=120.,
        caseSeconds=600,wallSeconds=3600,
        resources=dict(maximumWorkers=8,logicalCpusPerLane=4,reserveGiB=32,rssGateGiB=2,
            placementSampleSeconds=2,startupSlots=2),
        hashes={p:sha(p) for p in sorted(paths)},remoteHashes={manifest:sha(manifest)},
        automaticGames=False,defaultChanged=False,strengthEvidence=False)
    target=ROOT/'benchmarks/plans'/(identity+'.json')
    with target.open('x') as f:json.dump(plan,f,indent=2);f.write('\n')
    print(json.dumps(dict(plan=str(target.relative_to(ROOT)),pins=len(paths),cases=cases),indent=2))


if __name__=='__main__':main()

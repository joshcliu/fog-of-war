"""Seal an unchanged diagnostic patch, fresh private cases and paired game seeds."""
import ast
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
def read(p):return json.loads((ROOT/p).read_text())
def sha(p):return hashlib.sha256((ROOT/p).read_bytes()).hexdigest()


def main():
    review='results/guard-monotonic-review-2026-11-12-v1.json'
    assert read(review)['passed']
    old=read('benchmarks/plans/sketch5-guard-monotonic-2026-11-12-v1.json')
    patch='benchmarks/guard_monotonic/patch.py';assert sha(patch)==old['hashes'][patch]
    inventory=read('results/sketch5-public-policy-foundation-2026-11-12-v1/inventory.json')
    excluded={g['group']for g in inventory['games']if g['teachers']}
    for version in (1,2):
        excluded.update(c['group']for c in read(f'benchmarks/plans/sketch5-public-prior-foundation-2026-11-12-v{version}.json')['cases'])
    games=sorted(inventory['games'],key=lambda g:hashlib.sha256(('95620000:'+g['id']).encode()).hexdigest())
    cases=[]
    for i,ply in enumerate((24,25,40,41)):
        game=next(g for g in games if g['group']not in excluded and g['plies']>ply)
        excluded.add(game['group'])
        cases.append(dict(id=game['id'],replay=game['path'],group=game['group'],sha256=game['sha256'],
            ply=ply,side='white'if ply%2==0 else'black',seed=95620001+i))
    identity='sketch5-guard-monotonic-games-2026-11-12-v1'
    protocol='docs/guard-monotonic-games-2026-11-12.md';payload=old['payload']
    paths={protocol,review,patch,'scripts/remote_guard_games.py','scripts/remote_guard_games_status.py',
        'scripts/learning/guard_games_worker.py','benchmarks/misty_thp/launch.py',
        'benchmarks/guard_monotonic/review.py',old['protocol']}
    paths.update(str(p.relative_to(ROOT))for p in (ROOT/'benchmarks/guard_monotonic_games').glob('*.py'))
    paths.update(c['replay']for c in cases)
    pending=list(paths);seen=set()
    while pending:
        name=pending.pop()
        if name in seen:continue
        seen.add(name);p=ROOT/name
        if p.suffix!='.py':continue
        for node in ast.walk(ast.parse(p.read_text())):
            modules=[]
            if isinstance(node,ast.Import):modules=[a.name for a in node.names]
            elif isinstance(node,ast.ImportFrom)and node.module:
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
    native=[s['sha256']for p,s in read(manifest)['files'].items()if p.startswith('correctness/native/')and p.endswith('.so')]
    assert len(native)==1
    def specs(stage,first,n):
        return [dict(id=f'{stage}-{seed}-'+('white'if white else'black'),seed=seed,white=white,opponent='fogitos-v5')
                for seed in range(first,first+n)for white in (True,False)]
    plan=dict(id=identity,status='registered',registeredAt=datetime.now(timezone.utc).isoformat(),
        runner='benchmarks/guard_monotonic_games/study.py',output='results/'+identity,protocol=protocol,
        resourceProfile='learning-rss-v1',python=old['python'],qualificationReview=review,
        qualificationSeed=95620000,qualificationIterations=4,cases=cases,
        qualifiedNativeSha256=native[0],opponent=dict(root=payload,manifestSha256=sha(manifest)),
        resources=dict(maximumWorkers=24,logicalCpusPerLane=4,reserveGiB=32,rssGateGiB=8,aggregateRssGiB=64,
            placementSampleSeconds=2,startupSlots=2,startupQueueSeconds=300),
        timeControls=dict(safety=dict(baseSeconds=30.,incrementSeconds=.5),screen=dict(baseSeconds=180.,incrementSeconds=2.)),
        safety=specs('safety',95600001,4),screen=specs('screen',95610001,12),
        maxPlies=800,maxOvershootSeconds=.15,maxTransportGapSeconds=2.,maxGameSeconds=3600,wallSeconds=14400,
        minimumPoints=15,hashes={p:sha(p)for p in sorted(paths)},remoteHashes={manifest:sha(manifest)},
        automaticConfirmation=False,defaultChanged=False,arenaUpload=False)
    target=ROOT/'benchmarks/plans'/(identity+'.json')
    with target.open('x')as stream:json.dump(plan,stream,indent=2);stream.write('\n')
    print(json.dumps(dict(plan=str(target.relative_to(ROOT)),pins=len(paths),cases=cases,safety=8,screen=24),indent=2))


if __name__=='__main__':main()

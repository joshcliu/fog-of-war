"""Seal source dependencies, qualified weights/native, and fresh game pairs."""
import ast
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
def read(p):return json.loads((ROOT/p).read_text())
def sha(p):return hashlib.sha256((ROOT/p).read_bytes()).hexdigest()


def main():
    identity='sketch5-public-prior-games-2026-11-12-v1'
    qualification='results/public-prior-foundation-review-2026-11-12-v2.json'
    review=read(qualification);assert review['passed'] and review['mechanismGatePassed']
    prior=read('benchmarks/plans/sketch5-public-prior-foundation-2026-11-12-v2.json')
    build_manifest=prior['output']+'/build-manifest.json'
    native=next((p,h) for p,h in read(build_manifest)['hashes'].items() if '/candidate/native/' in p and p.endswith('.so'))
    model=prior['output']+'/current-95110001.json'
    opponent=prior['payload'];protocol='docs/public-prior-games-2026-11-12-v1.md'
    paths={protocol,qualification,build_manifest,prior['output']+'/gate.json',prior['output']+'/conversion.json',
           'scripts/remote_prior_games.py','scripts/remote_prior_games_status.py','scripts/learning/prior_games_worker.py'}
    paths.update(str(p.relative_to(ROOT)) for p in (ROOT/'benchmarks/public_prior_games').glob('*.py'))
    paths.update(['benchmarks/public_prior/inference.py','benchmarks/public_policy/learning_data.py',
                  'benchmarks/public_policy/private_stream.py','benchmarks/misty_thp/launch.py'])
    # Conservative static closure of repository Python imports. Frozen payload
    # files are separately pinned by its complete immutable package manifest.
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
                    file=parent/rel
                    if file.is_file():
                        dep=str(file.relative_to(ROOT));paths.add(dep)
                        if dep not in seen:pending.append(dep)
                        break
    safety=[];screen=[]
    for pair in range(4):
        for white in (True,False):
            seed=95300001+pair;safety.append(dict(id=f'safety-{seed}-'+('white' if white else 'black'),seed=seed,white=white,opponent='uniform'))
    for pair in range(12):
        for opponent_name,first in [('uniform',95310001),('fogitos-v5',95320001)]:
            for white in (True,False):
                seed=first+pair;screen.append(dict(id=f'screen-{seed}-'+('white' if white else 'black'),seed=seed,white=white,opponent=opponent_name))
    plan=dict(id=identity,status='registered',registeredAt=datetime.now(timezone.utc).isoformat(),
        runner='benchmarks/public_prior_games/study.py',output='results/'+identity,protocol=protocol,
        resourceProfile='learning-rss-v1',python=prior['python'],build=prior['build'],buildManifest=build_manifest,
        qualificationReview=qualification,model=model,modelSha256=sha(model),qualifiedNativeSha256=native[1],mixture=.25,
        opponent=dict(root=opponent,manifestSha256=sha(opponent+'/package-manifest.json')),
        resources=dict(maximumWorkers=24,logicalCpusPerLane=4,reserveGiB=32,rssGateGiB=8,aggregateRssGiB=64,
                       placementSampleSeconds=2,startupSlots=2,startupQueueSeconds=300),
        timeControls=dict(safety=dict(baseSeconds=30.,incrementSeconds=.5),screen=dict(baseSeconds=180.,incrementSeconds=2.)),
        safety=safety,screen=screen,maxPlies=800,maxOvershootSeconds=.15,maxTransportGapSeconds=2.,
        maxGameSeconds=3600,wallSeconds=14400,minimumPoints=15,
        hashes={p:sha(p) for p in sorted(paths)},remoteHashes={model:sha(model),
            opponent+'/package-manifest.json':sha(opponent+'/package-manifest.json')},
        automaticConfirmation=False,defaultChanged=False,arenaUpload=False)
    target=ROOT/'benchmarks/plans'/(identity+'.json')
    with target.open('x') as f:json.dump(plan,f,indent=2);f.write('\n')
    print(json.dumps(dict(plan=str(target.relative_to(ROOT)),sourcePins=len(paths),safety=len(safety),screen=len(screen)),indent=2))


if __name__=='__main__':main()

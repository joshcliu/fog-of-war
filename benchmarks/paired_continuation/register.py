"""Freeze ordinal own-bot parents and score-based alternatives before rollouts."""
import ast
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
def read(p):return json.loads((ROOT/p).read_text())
def sha(p):return hashlib.sha256((ROOT/p).read_bytes()).hexdigest()
def digest(x):return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def main():
    from benchmarks.public_prior.features import prefix
    parent='results/sketch5-guard-monotonic-games-2026-11-12-v2'
    review='results/guard-monotonic-games-review-2026-11-12-v2.json'
    assert read(review)['passed'] and not read(parent+'/terminal.json')['failed']
    cases=[];skips=[]
    for seed in range(95710001,95710009):
        minimum=24 if seed<95710004 else 40 if seed<95710006 else 60
        for color in ('white','black'):
            folder=f'{parent}/screen-{seed}-{color}/game'
            replay=read(folder+'/replay.json')
            metrics=folder+'/opponent-metrics.jsonl'
            rows=[json.loads(s) for s in (ROOT/metrics).read_text().splitlines()]
            row=next((r for r in rows if r['ply']>=minimum),None)
            if row is None:
                skips.append(dict(seed=seed,candidateColor=color,minimumPly=minimum,reason='game ended before cutoff'))
                continue
            side='black' if color=='white' else 'white';ply=row['ply']
            assert replay[side]=='Frozen Fogitos v5'
            private={s:dict(observations=[f[s] for f in replay['frames'][:ply+1]],
                ownMoves={str(n):replay['frames'][n+1]['move'] for n in range(ply)
                    if (n%2==0)==(s=='white')}) for s in ('white','black')}
            # Compare against actual private wire logs, not inferred opponent moves.
            for s in private:
                seen={};own={}
                for event in replay['protocol']['events']:
                    if event['side']!=s or event['ply'] is None:continue
                    n,text=event['ply'],event['text']
                    if n<=ply and event['direction']=='input' and len(text)==64 and set(text)<=set('?-PNBRQKpnbrqk'):
                        assert n not in seen;seen[n]=text
                    if n<ply and event['direction']=='output' and text.startswith('move '):own[str(n)]=text[5:]
                assert private[s]==dict(observations=[seen[n] for n in range(ply+1)],ownMoves=own)
            exported=prefix(replay,side,ply);legal=exported['features']['legal']
            values=row['kingGuard']['values'];chosen=row['move']
            assert chosen in legal and chosen in values
            alternatives=sorted((m for m in values if m in legal and m!=chosen),key=lambda m:(-values[m],m))
            assert alternatives
            i=len(cases)
            cases.append(dict(id=f'pair-{seed-95710000:02d}-{side}',family=f'guard-v2-{seed}',
                replay=folder+'/replay.json',replaySha256=sha(folder+'/replay.json'),metrics=metrics,
                side=side,ply=ply,minimumPly=minimum,actions=[chosen,alternatives[0]],actionValues=values,
                legalActions=legal,privateHashes={s:digest(v) for s,v in private.items()},
                qualificationSeed=96000001+100000*i,
                rolloutSeeds=[970000001+100000*i+j for j in range(8)]))
    assert len(cases)==15 and len(skips)==1 and len({c['family'] for c in cases})==8
    identity='sketch5-paired-actions-2026-11-12-v1';protocol='docs/paired-action-continuations-2026-11-12.md'
    payload='results/sketch5-fogitos-v5-release-2026-11-07-v1/relocated'
    paths={protocol,review,'scripts/remote_paired_actions.py','scripts/remote_paired_actions_status.py',
        'scripts/learning/paired_actions_worker.py','scripts/remote_worker.py','scripts/learning/process_tree.py',
        'benchmarks/continuation_value/actor_v3.py','benchmarks/continuation_value/worker_v3.py'}
    paths.update(str(p.relative_to(ROOT)) for p in (ROOT/'benchmarks/paired_continuation').glob('*.py'))
    paths.update(c[key] for c in cases for key in ('replay','metrics'))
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
        runner='benchmarks/paired_continuation/study.py',output='results/'+identity,protocol=protocol,
        resourceProfile='learning-rss-v1',python='.build/misty-system-allocator-v1/venv/bin/python',
        payload=payload,cases=cases,skips=skips,qualificationSeconds=600,rolloutSeconds=3600,
        maximumAbsolutePly=800,wallSeconds=14400,bootstrapSeed=97990001,bootstrapReplicates=20000,
        resources=dict(maximumWorkers=48,logicalCpusPerLane=4,reserveGiB=32,rssGateGiB=8,
            aggregateRssGiB=64,placementSampleSeconds=2,startupSlots=2),
        hashes={p:sha(p) for p in sorted(paths)},remoteHashes={manifest:sha(manifest)},
        automaticTraining=False,automaticStrengthGames=False,defaultChanged=False,strengthEvidence=False)
    target=ROOT/'benchmarks/plans'/(identity+'.json')
    with target.open('x') as f:json.dump(plan,f,indent=2);f.write('\n')
    print(json.dumps(dict(plan=str(target.relative_to(ROOT)),pins=len(paths),parents=len(cases),
        families=len({c['family'] for c in cases}),continuations=sum(2*len(c['rolloutSeeds']) for c in cases),skips=skips),indent=2))


if __name__=='__main__':main()

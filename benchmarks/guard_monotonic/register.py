"""Export fixed private component inputs and seal the diagnostic before execution."""
import ast
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
def read(p):return json.loads((ROOT/p).read_text())
def sha(p):return hashlib.sha256((ROOT/p).read_bytes()).hexdigest()
def save(p,x):
    with (ROOT/p).open('x')as f:json.dump(x,f,indent=2);f.write('\n')


def main():
    from benchmarks.public_policy.private_stream import export_actor
    from referee import FowBoard,observation,fow_moves
    source='results/sketch5-public-prior-games-2026-11-12-v2'
    review='results/public-prior-games-review-2026-11-12-v2.json';assert read(review)['passed']
    cases=[];excluded=[];evidence={}
    for game in sorted((ROOT/source).glob('*/game')):
        spec=json.loads((game/'spec.json').read_text());replay=json.loads((game/'replay.json').read_text())
        for actor in ('candidate','opponent'):
            side=spec['white'] if actor=='candidate'else not spec['white'];color='white'if side else'black'
            features={r['features']['ply']:r['features']for r in export_actor(replay,color)}
            path=game/(actor+'-metrics.jsonl');first=False
            for line in path.read_text().splitlines():
                row=json.loads(line);guards=[g for g in row['guards']if g['name']=='_catastrophe_prune'and g['completed']]
                if not guards:continue
                assert len(guards)==1;guard=guards[0];changed=guard['input']!=guard['output']
                if not changed and first:continue
                identity=game.parent.name+'-'+actor+'-'+str(row['ply'])
                feature=features[row['ply']];values=(row.get('kingGuard')or{}).get('values',{})
                if not row['roots'] or guard['input']not in values or not set(values)<=set(feature['legal']):
                    excluded.append(dict(id=identity,reason='No canonical saved value/root/input context'));continue
                for fen in row['roots']:
                    b=FowBoard(fen);assert b.turn==side and observation(b,side)==feature['view']
                    assert set(values)<={m.uci()for m in fow_moves(b)}
                if not changed:first=True
                cases.append(dict(id=identity,side=color,view=feature['view'],ply=row['ply'],
                    roots=row['roots'],values=values,move=guard['input'],legal=feature['legal'],
                    recordedOutput=guard['output'],selectedFor='changed'if changed else'first unchanged',
                    sourceMetrics=str(path.relative_to(ROOT))))
            for p in (path,game/'replay.json',game/'spec.json'):
                rel=str(p.relative_to(ROOT));evidence[rel]=sha(rel)
    inputs='benchmarks/guard_monotonic/inputs-v1.json'
    save(inputs,dict(cases=cases,excluded=excluded,sourceEvidence=evidence,
        refereeTruthIncluded=False,selectionUsesOutcome=False,exactLivePruneSample=False))
    identity='sketch5-guard-monotonic-2026-11-12-v1';protocol='docs/guard-monotonic-diagnostic-2026-11-12.md'
    paths={protocol,inputs,review,'scripts/remote_guard.py','scripts/remote_guard_status.py','scripts/learning/guard_worker.py'}
    paths.update(str(p.relative_to(ROOT))for p in (ROOT/'benchmarks/guard_monotonic').glob('*.py'))
    pending=list(paths);seen=set()
    while pending:
        name=pending.pop()
        if name in seen:continue
        seen.add(name);p=ROOT/name
        if p.suffix!='.py':continue
        for node in ast.walk(ast.parse(p.read_text())):
            modules=[]
            if isinstance(node,ast.Import):modules=[a.name for a in node.names]
            elif isinstance(node,ast.ImportFrom)and node.module:modules=[node.module,*[node.module+'.'+a.name for a in node.names]]
            for module in modules:
                rel=Path(*module.split('.')).with_suffix('.py')
                for parent in (ROOT,ROOT/'benchmarks',ROOT/'vendor/mit-starter'):
                    f=parent/rel
                    if f.is_file():
                        dep=str(f.relative_to(ROOT));paths.add(dep)
                        if dep not in seen:pending.append(dep)
                        break
    payload='results/sketch5-fogitos-v5-release-2026-11-07-v1/relocated'
    plan=dict(id=identity,status='registered',registeredAt=datetime.now(timezone.utc).isoformat(),
        runner='benchmarks/guard_monotonic/study.py',output='results/'+identity,protocol=protocol,
        resourceProfile='learning-rss-v1',python='.build/misty-system-allocator-v1/venv/bin/python',
        payload=payload,inputs=inputs,seed=95500001,contractSeed=95510001,caseSeconds=120,wallSeconds=3600,
        resources=dict(maximumWorkers=24,logicalCpusPerLane=4,reserveGiB=32,rssGateGiB=2,placementSampleSeconds=2),
        hashes={p:sha(p)for p in sorted(paths)},remoteHashes={payload+'/package-manifest.json':sha(payload+'/package-manifest.json')},
        automaticGames=False,defaultChanged=False,strengthEvidence=False)
    target='benchmarks/plans/'+identity+'.json';save(target,plan)
    print(json.dumps(dict(plan=target,cases=len(cases),excluded=len(excluded),sourcePins=len(paths))))


if __name__=='__main__':main()

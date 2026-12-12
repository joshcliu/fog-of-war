"""Select the first exchange disagreement in every private game before opening its replay."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from statistics import median
import hashlib
import json
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.compute_slot import compute_slot
from benchmarks.exchange_choice.policy import propose
from benchmarks.submission_composition.study import read,save,sha
from benchmarks.trajectory_value.register_middlegames import export

DESIGN=Path('benchmarks/exchange_choice/design.json')


def inspect(path):
    folder=ROOT/path
    role=read(folder/'opponent.launch.json')
    spec=read(folder/'spec.json')
    assert role['candidate']=='Fogitos v5 — combined correctness repair' and spec['stage']=='population'
    side='black' if spec['color']=='white' else 'white'
    times=[]
    choice=None
    with (folder/'opponent.jsonl').open() as stream:
        for text in stream:
            row=json.loads(text)
            if row['ply']<16:continue
            if row['ply']>64:break
            assert (side=='white')==(row['ply']%2==0)
            started=time.monotonic()
            choice=propose(row)
            times.append(time.monotonic()-started)
            if choice:
                choice['ply']=row['ply']
                break
    return dict(path=path,seed=spec['seed'],side=side,times=times,choice=choice)


def main():
    p=read(ROOT/DESIGN)
    dest=(ROOT/p['origins']).parent
    dest.mkdir(exist_ok=False)
    paths=[]
    for src in p['sources']:
        folders=sorted((ROOT/'results'/src).glob('*/population*/game/opponent.launch.json'))
        paths.extend(str(f.parent.relative_to(ROOT)) for f in folders
                     if read(f)['candidate']=='Fogitos v5 — combined correctness repair')
    assert paths and len(paths)==len(set(paths))
    with ProcessPoolExecutor(8) as pool:
        rows=list(pool.map(inspect,paths))
    save(dest/'private-choices.json',rows)
    # Only the prefix & clock of a privately selected intervention determine the branch.
    seeds,openings=set(),set()
    for f in (ROOT/'benchmarks/plans').glob('*.json'):
        if 'exchange' not in f.name and 'material' not in f.name and 'continuation' not in f.name:continue
        old=read(f)
        if not isinstance(old,dict):continue
        cases=old.get('cases')
        if not isinstance(cases,dict):continue
        for c in cases.values():
            if not isinstance(c,dict) or not isinstance(c.get('opening'),str):continue
            seeds.add(c.get('originSeed'))
            openings.add(tuple(c['opening'].split()))
    def rank(r):
        return hashlib.sha256((p['id']+'/'+r['path']).encode()).digest()
    picks=[]; colors=Counter(); checked={}
    sides=('white','black')
    ordered={s:iter(sorted((r for r in rows if r['choice'] and r['side']==s),key=rank)) for s in sides}
    for _ in range(p['maximumCases']//2):
        for s in sides:
            for r in ordered[s]:
                if r['seed'] in seeds:continue
                folder=ROOT/r['path']; spec=read(folder/'spec.json')
                frames=read(folder/'replay.json')['frames']
                opening=tuple(f['move'] for f in frames[1:9])
                if len(opening)!=8 or opening in openings:continue
                ch=r['choice'];ply=ch['ply']
                assert ch['observation']==frames[ply][s] and ch['native']==frames[ply+1]['move']
                picks.append((folder,dict(spec,color=s),opening,frames,(ply,ch['native'],ch['alternative'],ch)))
                seeds.add(r['seed']); openings.add(opening);colors[s]+=1
                break
    times=sorted(t for r in rows for t in r['times'])
    summary=dict(games=len(rows),triggered=sum(bool(r['choice']) for r in rows),eligibleByColor=dict(Counter(r['side'] for r in rows if r['choice'])),
                 selectedByColor=dict(colors),turnsScreened=len(times),medianSeconds=median(times),p95Seconds=times[int(.95*(len(times)-1))],
                 designSha=sha(ROOT/DESIGN),choicesSha=sha(dest/'private-choices.json'),passed=len(picks)==p['maximumCases'])
    save(dest/'supply.json',summary)
    print(summary,flush=True)
    if summary['passed']:
        cases=export(p,picks,checked)
        for folder,*_ in picks:
            for name in ('opponent.launch.json','opponent.jsonl'):
                checked[str((folder/name).relative_to(ROOT))]=sha(folder/name)
        save(dest/'selected.json',cases);save(dest/'sources.json',checked)

if __name__=='__main__':
    with compute_slot('seal private exchange matches'):main()

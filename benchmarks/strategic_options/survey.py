"""Screen private histories, seal the planned actions, then audit observations that followed v5."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from pathlib import Path
from statistics import median
from time import monotonic
import json
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.compute_slot import compute_slot
from benchmarks.strategic_options.policy import Options
from benchmarks.submission_composition.study import read,save,sha

HERE=Path(__file__).resolve().parent
DESIGN=HERE/'design.json'
SOURCE='results/sketch5-king-posterior-games-2026-11-17-rc1'


def model_paths():
    p=read(ROOT/'benchmarks/plans/contextual-history-and-replies-2026-11-16-v1.json')
    return ROOT/p['lookup'],ROOT/p['head']


def inspect(job):
    directory,seat,opening,seed,out=job
    frames=read(directory/'replay.json')['frames']
    engine=Options(out/'options.so',*model_paths())
    counts=Counter()
    timing=[]
    selected=None
    with (directory/'candidate.jsonl').open() as f:
        for row in map(json.loads,f):
            ply=row['ply']
            if not 16<=ply<=95:continue
            start=monotonic()
            info,tables=engine.decide(row,frames[ply][seat],start+.25)
            elapsed=monotonic()-start
            counts[info['reason']]+=1
            if info['reason'] not in ('ineligible','low live supply'):timing.append(elapsed)
            if info['reason']=='changed':
                selected=dict(privateView=frames[ply][seat],ply=ply,roots=row['roots'],digest=row['digest'],
                              info=info,seconds=elapsed,tables=tables)
                break
    return dict(game=str(directory.relative_to(ROOT)),seat=seat,opening=opening,seed=seed,
                selected=selected,counts=counts,timing=timing)


def main():
    d=read(DESIGN)
    out=ROOT/'results'/d['id'];out.mkdir(exist_ok=False)
    save(out/'design.json',d)
    from benchmarks.strategic_options.verify import mechanics
    cpp=HERE/'options.cpp'
    subprocess.run(['c++','-O3','-std=c++17','-shared','-fPIC',str(cpp),'-o',str(out/'options.so')],check=True)
    save(out/'mechanics.json',mechanics(Options(out/'options.so',*model_paths())))
    plans=read(ROOT/'benchmarks/plans/sketch5-full-menu-release-2026-11-17-v1.json')
    old=read(ROOT/'benchmarks/full_menu_challenger/transfer-design.json')
    exchange=read(ROOT/old['origin'])
    archive=read(ROOT/exchange['source'])
    banned_seed=set();banned_open=set()
    for plan,indices in [(plans,list(plans['cases'])),(archive,[str(read(ROOT/f)['origin']) for f in exchange['inputs']])]:
        for idx in indices:
            c=plan['cases'][idx]
            banned_seed.add(c.get('originSeed',c.get('seed')))
            prefix=read(ROOT/plan['discovery']/c['id']/'prefix.json')
            banned_open.add(' '.join(x['move'] for x in prefix[:8]))
    source=ROOT/SOURCE
    jobs=[]
    for g in read(source/'protocol.json')['games']:
        if g['arm']!='release' or g['stage']!='population':continue
        folder=source/'release'/g['id']/'game'
        spec=read(folder/'spec.json')
        frames=read(folder/'replay.json')['frames']
        opening=' '.join(f['move'] for f in frames[1:9])
        if spec['seed'] not in banned_seed and opening not in banned_open and len(frames)>=9:
            jobs.append((folder,spec['color'],opening,spec['seed'],out))
    jobs.sort(key=lambda x:sha256((d['id']+str(x[0].relative_to(ROOT))).encode()).digest())
    pins={str(f.relative_to(ROOT)):sha(f) for f in [DESIGN,cpp,HERE/'policy.py',Path(__file__),HERE/'verify.py',
           ROOT/'native/belief.cpp',ROOT/'benchmarks/contextual_search/history.cpp',*model_paths(),
           out/'options.so',source/'protocol.json',*(j[0]/n for j in jobs for n in ('candidate.jsonl','replay.json','spec.json'))]}
    save(out/'pins.json',pins)
    with ProcessPoolExecutor(max_workers=6) as pool:
        for i,r in enumerate(pool.map(inspect,jobs)):
            save(out/f'game-{i:03d}.json',r)
    files=sorted(out.glob('game-*.json'))
    save(out/'sealed.json',{f.name:sha(f) for f in files})
    selected=[];seen=set();opened=set()
    counts=Counter();measured=[];changes=[]
    covered=eligible=0
    for f in files:
        r=read(f);counts.update(r['counts']);measured.extend(r['timing'])
        item=r['selected']
        if item is None:continue
        changes.append(item['seconds'])
        if r['seed'] in seen or r['opening'] in opened:continue
        seen.add(r['seed']);opened.add(r['opening']);info=item['info'];ply=item['ply'];side=r['seat']
        frames=read(ROOT/r['game']/'replay.json')['frames']
        assert frames[ply+1]['move']==info['native']
        real=None;next_move=None
        if ply+3<len(frames):
            actual='|'.join(frames[k][side] for k in (ply+1,ply+2))
            real=item['tables'][info['native']].get(actual)
            next_move=frames[ply+3]['move'];covered+=real is not None;eligible+=1
        selected.append(dict(seat=side,game=r['game'],seed=r['seed'],ply=ply,native=info['native'],chosen=info['move'],
                             kind='attack' if info['move']==info['attack'] else 'evacuation',forecast=info['values'],
                             ordinaryPathPolicy=real,actualNext=next_move))
    sides=Counter(r['seat'] for r in selected); kinds=Counter(r['kind'] for r in selected)
    pct=sum(t<=.260 for t in changes)/len(changes) if changes else 0
    passed=len(selected)>=8 and all(sides[s]>=2 for s in ('white','black')) and len(kinds)==2 and pct>=.9
    summary=dict(files=len(files),turns=sum(counts.values()),reasons=counts,distinctChanged=len(selected),sides=sides,kinds=kinds,
                 ordinaryFollowupCoverage=[covered,eligible],modifiedWithinTime=pct,changesMedianSeconds=median(changes) if changes else None,
                 analyzedMedianSeconds=median(measured) if measured else None,passed=passed,selected=selected)
    save(out/'review.json',summary);print({k:v for k,v in summary.items() if k!='selected'},flush=True)
    assert all(sha(ROOT/f)==h for f,h in pins.items())


if __name__=='__main__':
    with compute_slot('full-menu strategic attack and evacuation options with contingent follow-up'):
        main()

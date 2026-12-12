"""Independent frozen-v5 supply and prospective, paired terminal tests."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from pathlib import Path
from statistics import median
import random
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.full_menu_challenger.register import exclusions,inspect,export
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha


def register():
    design=Path(__file__).with_name('release-design.json')
    d=read(design)
    destination=ROOT/d['discovery']
    destination.mkdir(exist_ok=False)
    save(destination/'design.json',d)
    p0=read(ROOT/d['template'])
    prev=read(ROOT/'benchmarks/plans/sketch5-private-material-exchange-2026-11-16-v1.json')
    seeds,openings=exclusions(prev)
    for r in read(ROOT/d['previous']):
        seeds.add(r['seed'])
        openings.add(tuple(r['opening']))
    directories=[]
    prequalified=[]
    archive='results/sketch5-fogitos-v5-release-2026-11-07-v1/fogitos-v5.zip'
    for name in d['sources']:
        base=ROOT/'results'/name
        proto=read(base/'protocol.json')
        assert proto['archives']['release']==archive and (base/'independent-review.json').is_file()
        for g in proto['games']:
            if g['arm']!='release' or g['stage']!='population':continue
            folder=base/'release'/g['id']/'game'
            spec=read(folder/'spec.json')
            assert spec['seed']==g['seed'] and spec['color']==g['color']
            directories.append(folder)
            first=tuple(f['move'] for f in read(folder/'replay.json')['frames'][1:9])
            if len(first)==8 and spec['seed'] not in seeds and first not in openings:
                prequalified.append(folder)
    assert len(set(directories))==len(directories)==240
    prequalified.sort(key=lambda f:sha256((d['orderSalt']+str(f.relative_to(ROOT))).encode()).digest())
    with ProcessPoolExecutor(max_workers=6) as pool:
        rows=list(pool.map(inspect,prequalified))
    save(destination/'private-screen.json',rows)
    groups={s:[r for r in rows if r['found'] and r['seat']==s] for s in ('white','black')}
    winners=[]
    for _ in range(d['maximumFamilies']//2):
        pair=[]
        for group in groups.values():
            while group:
                r=group.pop(0)
                opening=tuple(r['opening'])
                if r['seed'] in seeds or opening in openings:continue
                pair.append(r);seeds.add(r['seed']);openings.add(opening);break
        if len(pair)!=2:break
        winners.extend(pair)
    timings=sorted(t for r in rows for t in r['seconds'])
    supply=dict(sourceGames=len(directories),eligibleGames=len(rows),turns=len(timings),
                frequencies=sum((Counter(r['counts']) for r in rows),Counter()),changes=sum(bool(r['found']) for r in rows),
                perColor=dict(Counter(r['seat'] for r in rows if r['found'])),selected=len(winners),
                medianSeconds=median(timings) if timings else None,p95Seconds=timings[int(.95*(len(timings)-1))] if timings else None)
    save(destination/'supply.json',supply)
    print(supply,flush=True)
    if len(winners)<d['minimumFamilies']:return
    remote={k:v for k,v in p0['remoteHashes'].items() if k.endswith('manifest.json')}
    for r in rows:
        for name in ('candidate.jsonl','spec.json','replay.json'):
            f=Path(r['folder'])/name
            remote[str(f)]=sha(ROOT/f)
    remote[archive]=sha(ROOT/archive)
    origins=d['discovery']+'/origins'
    selected=[]
    for r in winners:
        f=ROOT/r['folder']
        selected.append((f,read(f/'spec.json'),r['opening'],read(f/'replay.json')['frames'],r['found']))
    cases=export(dict(origins=origins),selected,remote)
    plan={k:p0[k] for k in ('python','payload','nativePython','resources','rosterPlan','branchWallSeconds','wallSeconds','opponents','maxSuffixPlies','runner')}
    assert plan['opponents']==['release','misty-resolve']
    jobs=[]
    for case in cases.values():
        for oi,op in enumerate(plan['opponents']):
            for rep in range(d['repeats']):
                seed=d['seedBase']+128*case['index']+16*oi+rep*2
                for action in (0,1):
                    jobs.append(dict(parent=case['index'],opponent=op,repeat=rep,action=action,seed=seed))
    random.Random(d['seedBase']).shuffle(jobs)
    pilot=[next(j for j in jobs if j['parent']==j['repeat']==0 and j['opponent']==op and j['action']==a)
           for op in plan['opponents'] for a in (0,1)]
    jobs=[dict(index=i,**j) for i,j in enumerate(pilot+[j for j in jobs if j not in pilot])]
    pins={k:v for k,v in p0['hashes'].items() if Path(k).parts[0] in ('scripts','benchmarks','research','vendor')}
    for f in [design,Path(__file__),Path(__file__).with_name('register.py'),Path(__file__).with_name('mechanics.py'),
              Path(__file__).with_name('policy.py'),ROOT/'benchmarks/exchange_branches/proposal.py',
              ROOT/'benchmarks/king_support/proposal.py',ROOT/'benchmarks/trajectory_value/register_middlegames.py',
              ROOT/'benchmarks/conditional_king/policy.py',ROOT/'benchmarks/private_danger/histogram.py',
              ROOT/d['template'],ROOT/d['previous'],*destination.rglob('*.json')]:
        pins[str(f.relative_to(ROOT))]=sha(f)
    assert all(sha(ROOT/k)==v for k,v in pins.items())
    plan.update(id=d['id'],output='results/'+d['id'],cases=cases,jobs=jobs,hashes=pins,remoteHashes=remote,
                discovery=origins,seedBase=d['seedBase'],repeats=d['repeats'],design=str(design.relative_to(ROOT)))
    save(ROOT/'benchmarks/plans'/(d['id']+'.json'),plan)
    print('Sealed',len(cases),'origins and',len(jobs),'terminal comparisons.',flush=True)

if __name__=='__main__':
    with compute_slot('seal prospective full-menu interventions from frozen v5 games'):
        register()

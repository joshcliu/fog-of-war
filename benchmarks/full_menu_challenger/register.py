"""Select moves from private logs, export both player histories, and seal matched Linux jobs."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from pathlib import Path
from statistics import median
import random
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.compute_slot import compute_slot
from benchmarks.full_menu_challenger.policy import propose
from benchmarks.submission_composition.study import read,save,sha
from benchmarks.trajectory_value.register_middlegames import export

DESIGN=Path(__file__).with_name('design-legal-v2.json')


def exclusions(template):
    seeds=set()
    opens=set()
    audit=ROOT/'results/sketch5-wide-refine-confirm-2026-11-17-v1/wide'
    for directory in audit.glob('population-*/game'):
        frames=read(directory/'replay.json')['frames']
        seeds.add(int(directory.parent.name.split('-')[-2]))
        opens.add(tuple(f['move'] for f in frames[1:9]))
    def add(plan,c):
        prefix=read(ROOT/plan['discovery']/c['id']/'prefix.json')
        seeds.add(c.get('originSeed',c.get('seed')))
        opens.add(tuple(e['move'] for e in prefix[:8]))
    for c in template['cases'].values():
        add(template,c)
    comparison=read(ROOT/'benchmarks/plans/sketch5-observation-root-decisions-2026-11-17-v1.json')
    prior=read(ROOT/comparison['source'])
    for name in comparison['inputs']:
        add(prior,prior['cases'][str(read(ROOT/name)['origin'])])
    return seeds,opens


def inspect(folder):
    spec=read(folder/'spec.json')
    seat=spec['color']
    frames=read(folder/'replay.json')['frames']
    # Only the acting player's current private board is passed to propose.
    opening=tuple(f['move'] for f in frames[1:9])
    counts=Counter()
    times=[]
    changed=None
    with (folder/'candidate.jsonl').open() as stream:
        import json
        for data in stream:
            r=json.loads(data)
            ply=r['ply']
            if not 16<=ply<=72:continue
            now=time.monotonic()
            ans=propose(r,frames[ply][seat])
            times.append(time.monotonic()-now)
            counts[ans['reason']]+=1
            if ans['move']!=ans['native']:
                assert frames[ply+1]['move']==ans['native']
                assert seat==('white' if ply%2==0 else 'black')
                changed=(ply,ans['native'],ans['move'],dict(ans,cohort='transfer',selectorSeconds=times[-1],
                                                          logDigest=r['digest'],privateObservation=frames[ply][seat]))
                break
    return dict(folder=str(folder.relative_to(ROOT)),seed=spec['seed'],seat=seat,opening=opening,
                found=changed,counts=counts,seconds=times)


def register():
    d=read(DESIGN)
    discovery=ROOT/d['discovery']
    discovery.mkdir(exist_ok=False)
    template=read(ROOT/d['template'])
    source=ROOT/d['source']
    parent=ROOT/template['payload']
    parent_base=parent.parents[1]
    assert sha(source/'fogitos-live-belief-rc1.zip')==sha(parent_base/'fogitos-live-belief-rc1.zip')==read(source/'independent-review.json')['archive']
    save(discovery/'design.json',d)
    candidates=sorted(source.glob('live/live-population-*/game'),key=lambda f:sha256((d['orderSalt']+f.parent.name).encode()).digest())
    assert len(candidates)==72
    with ProcessPoolExecutor(max_workers=6) as pool:
        rows=list(pool.map(inspect,candidates))
    save(discovery/'private-screen.json',rows)
    seeds,opens=exclusions(template)
    choices=[]
    by_color={s:[r for r in rows if r['found'] and r['seat']==s] for s in ('white','black')}
    for _ in range(d['maximumFamilies']//2):
        pending=[]
        for side,options in by_color.items():
            while options:
                r=options.pop(0);opening=tuple(r['opening'])
                if r['seed'] in seeds or opening in opens:continue
                seeds.add(r['seed']);opens.add(opening);pending.append(r);break
        if len(pending)<2:break
        choices.extend(pending)
    durations=sorted(t for r in rows for t in r['seconds'])
    counts=sum((Counter(r['counts']) for r in rows),Counter())
    report=dict(selected=len(choices),screenedGames=len(rows),turns=len(durations),reasons=counts,
                changedGames=sum(bool(r['found']) for r in rows),medianSeconds=median(durations),
                p95Seconds=durations[int(.95*(len(durations)-1))],selectedOrigins=[r['folder'] for r in choices])
    save(discovery/'supply.json',report)
    print({k:v for k,v in report.items() if k!='selectedOrigins'},flush=True)
    if len(choices)<d['minimumFamilies']:return
    remote={k:v for k,v in template['remoteHashes'].items() if '/package/' in k}
    for r in rows:
        for n in ('replay.json','spec.json','candidate.jsonl'):
            f=Path(r['folder'])/n
            remote[str(f)]=sha(ROOT/f)
    selected=[]
    for r in choices:
        f=ROOT/r['folder']
        selected.append((f,read(f/'spec.json'),r['opening'],read(f/'replay.json')['frames'],r['found']))
    origins=d['discovery']+'/origins'
    cases=export(dict(origins=origins),selected,remote)
    plan={k:template[k] for k in ('nativePython','python','rosterPlan','resources','wallSeconds','branchWallSeconds',
                                   'maxSuffixPlies','defenders','opponents','payload','runner')}
    jobs=[]
    for c in cases.values():
        for oi,opponent in enumerate(plan['opponents']):
            for repeat in range(d['repeats']):
                seed=d['seedBase']+128*c['index']+16*oi+2*repeat
                for action in (0,1):
                    jobs.append(dict(parent=c['index'],opponent=opponent,repeat=repeat,action=action,seed=seed))
    random.Random(d['seedBase']).shuffle(jobs)
    pilot=[next(j for j in jobs if j['parent']==j['repeat']==0 and j['opponent']==o and j['action']==a)
           for o in plan['opponents'] for a in (0,1)]
    jobs=[dict(index=i,**j) for i,j in enumerate(pilot+[j for j in jobs if j not in pilot])]
    pins={k:v for k,v in template['hashes'].items() if Path(k).parts[0] in ('benchmarks','scripts','research','vendor')}
    for f in [Path(__file__),DESIGN,Path(__file__).with_name('policy.py'),Path(__file__).with_name('mechanics.py'),
              ROOT/'benchmarks/exchange_branches/proposal.py',ROOT/'benchmarks/king_support/proposal.py',
              ROOT/'benchmarks/conditional_king/policy.py',ROOT/'benchmarks/private_danger/histogram.py',
              ROOT/d['template'],*sorted(discovery.rglob('*.json'))]:
        pins[str(f.relative_to(ROOT))]=sha(f)
    assert all(sha(ROOT/k)==v for k,v in pins.items())
    plan.update(id=d['id'],output='results/'+d['id'],cases=cases,jobs=jobs,hashes=pins,remoteHashes=remote,
                discovery=origins,seedBase=d['seedBase'],repeats=d['repeats'],design=str(DESIGN.relative_to(ROOT)))
    save(ROOT/'benchmarks/plans'/(d['id']+'.json'),plan)
    print(len(jobs),'matched continuations registered',flush=True)


if __name__=='__main__':
    with compute_slot('generate all-menu challengers from private histories and register terminal branches'):
        register()

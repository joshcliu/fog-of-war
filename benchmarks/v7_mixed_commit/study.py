"""Price a change to v7's randomized publication rule on authentic v7 trajectories."""
from collections import Counter, defaultdict
import gzip
import hashlib
import json
import math
from pathlib import Path
import random
from statistics import mean
import sys

from benchmarks.v7_mixed_commit.policy import probabilities
from benchmarks.v7_target_structure import twin_histories as source

ROOT=source.ROOT
ID='local-v7-mixed-commit-2026-11-27-v1'
PLAN=ROOT/'benchmarks/plans'/(ID+'.json')
OUT=ROOT/'results'/ID
ARMS=('modal','other')
SIDES=('white','black')
POINTS={'1-0':1.,'1/2-1/2':.5,'0-1':0.}


def register():
    archive=json.loads(source.OUTPUT.read_bytes())
    pins={}
    release = source.digest(ROOT/'dist/fogitos-v7-tactical32.zip')
    assert release == archive['release']
    for name in {block['source'] for block in archive['blocks']}:
        manifest = ROOT/'results'/name/'protocol.json'
        assert json.loads(manifest.read_bytes())['release'] == release
        pins[str(manifest.relative_to(ROOT))] = source.digest(manifest)
    assignments=[]
    families=set()
    for b in archive['blocks']:
        paths=[ROOT/'results'/b['source']/'direct'/f"direct-v7-{b['seed']}-v7-{s}" for s in SIDES]
        specs=[json.loads((path/'spec.json').read_bytes()) for path in paths]
        opening=specs[0]['opening']
        assert opening==specs[1]['opening'] and len(opening)==b['prefix']
        family='scripted/'+' '.join(opening[:2]) if opening else 'natural/'+str(b['seed'])
        families.add(family)
        assignments.append(dict(source=b['source'],seed=b['seed'],family=family,
                                paths=[str(z.relative_to(ROOT)) for z in paths]))
        for s,path in zip(specs,paths,strict=True):
            assert s['arm']==s['opponent']=='v7' and s['seed']==b['seed']
            receipt=path/'receipt.json';record=json.loads(receipt.read_bytes())
            assert record['opening']==opening and record['clock']==[180,2]
            assert len(record['commands'])==2
            for seat,cmd in zip(SIDES,record['commands'],strict=True):
                base = '/mnt/md0/jcliu/fog-of-war/'
                player = base+'.build/'+b['source']+'-players/v7'
                metrics = base+str(path.relative_to(ROOT))+'/'+seat+'.jsonl'
                env = ['env','-u','FOGITOS_EXACT_BELIEF','-u','FOGITOS_PRICE_SIGHTING','-u','FOGITOS_NIGHT']
                args = ['--seed',str(s[seat+'Seed']),'--metrics',metrics]
                if opening:
                    expected = [base+'.venv-attacker-v1/bin/python','-I','-S','-B',
                                base+'benchmarks/v8_sighting_preparation/opening_adapter.py',player,'v7',*args,'--laboratory']
                else:
                    paths_env = 'PATH='+':'.join(base+k+'/bin' for k in ('.venv-attacker-v1','.tools','.venv'))
                    expected = [paths_env+':/usr/local/bin:/usr/bin:/bin','bash',player+'/run.sh',*args]
                assert cmd == env+expected
            pins[str(receipt.relative_to(ROOT))]=source.digest(receipt)
    assert len(assignments)==len({b['seed'] for b in assignments})==300
    dev=set()
    for stratum in ('natural','scripted'):
        group=sorted((f for f in families if f.startswith(stratum+'/')),
                     key=lambda f:hashlib.sha256(('commit-odds/'+f).encode()).digest())
        dev.update(group[:len(group)//2])
    for b in assignments:b['split']='development' if b['family'] in dev else 'assessment'
    for f in [Path(__file__).resolve(),Path(__file__).with_name('policy.py'),source.OUTPUT,ROOT/'dist/fogitos-v7-tactical32.zip']:
        pins[str(f.relative_to(ROOT))]=source.digest(f)
    source.write(PLAN,dict(id=ID,assignments=assignments,pins=archive['pins']|pins,bootstrap=3591300001,
        intervention='Act on the first three non-prescribed ordinary searches with at least two published positive actions, some strict ranking, and modal probability <=0.90. Double the relative odds of the modal action(s), or instead of all remaining actions. Keep relative probabilities within each group unchanged. Both policies share exactly the release support, including all later search and emergency behavior. Compare playing policies from one seat at a time against the unmodified v7 opponent. No information from the unplayed alternative, rival history or referee board enters either rule.',
        identification='Assume v7 samples using the logged publication probabilities and its random draw has the usual independent-uniform interpretation, with identical conditional future engine behavior and clock accounting. For each candidate seat accumulate the product of new/old probabilities of actions actually played. Estimate the difference in terminal points using (product-1)*(points-0.5) per seat. Show normalized importance sampling, effective sample size, reward, color and natural/scripted splits. For up to one missing final decision allow ratios anywhere from 1/2 to 2 when the intervention can still act. Report lower/upper estimates and bootstrap the conservative lower estimate. Uncertain engine timing and seeded pseudorandomness require prospective games.',
        opportunity='An unchanged native draw can be retained with conditional probability min(1,new/old). Across the first three eligible choices, the product is the probability of following the same baseline path in this coupling. Even a win on every divergence can add at most (1-original points)*(1-product) in expectation under identical clocks and random streams. Give missing final choices the most favorable admissible probability of divergence. Also count the optimistic ceiling of winning every reachable game under any change inside the entire published support (all turns, any positive probabilities).',
        selection='Keep twins, both seats and each scripted opening family together. Distinct natural seeds are split within the common initial position. Lock the direction with the largest conservative development gain, preferring modal on ties. On the remaining groups require conservative gain >=0.03 points/game, positive family-bootstrap 95% lower bound, effective sample size >=60% of seats, positive gain in both seats and <=2% unresolved final decisions. Report realized modal frequency vs recorded probability. If the gate fails record the negative result and do not run games. Any qualifying research candidate still needs prospective games.'))


def load_game(path,arm_seat,game,logs):
    seat=SIDES[arm_seat]
    actions=game['frames'][arm_seat+1::2]
    missing=len(actions)-len(logs)
    assert missing in (0,1)
    count=0;all_mixed=False;observed=expected=0.
    weights={a:1. for a in ARMS};retain=weights.copy()
    for t,(frame,row) in enumerate(zip(actions,logs),1):
        assert row['move']==frame['move'] and row['decision']==t
        if row['decisionSource']!='search':continue
        p=row['strategy'];m=row['move']
        assert m==row['choice'] and m in p and math.isclose(sum(p.values()),1.,abs_tol=1e-7)
        assert all(v>0 for v in p.values())
        all_mixed|=len(p)>1
        if len(p)>1:assert row['pmax']==0.
        if count==3:continue
        q=probabilities(p,'modal')
        if q is None:continue
        count+=1
        leaders={m for m,v in p.items() if abs(v-max(p.values()))<=1e-12}
        observed+=int(m in leaders);expected+=sum(p[m] for m in leaders)
        for a in ARMS:
            ratio=(q if a=='modal' else probabilities(p,a))[m]/p[m]
            assert .5<=ratio<=2.
            weights[a]*=ratio;retain[a]*=min(1.,ratio)
    white=POINTS[game['result']]
    return dict(seat=seat,game=path.name,points=white if arm_seat==0 else 1.-white,
                eligible=count,anyMixed=all_mixed,missing=missing,uncertain=bool(missing and count<3),
                observedModal=observed,expectedModal=expected,weights=weights,retain=retain)


def delta(r,a,conservative=False):
    y=r['points']-.5
    w=r['weights'][a]
    if conservative and r['uncertain']:w*=.5 if y>=0 else 2.
    return (w-1)*y


def stats(rows,a):
    n=len(rows);ws=[r['weights'][a] for r in rows]
    assert n
    known=sum((r['points'] for r in rows))/n
    lower=mean(delta(r,a,True) for r in rows)
    high=mean(((w*(2. if r['points']>=.5 else .5) if r['uncertain'] else w)-1)*(r['points']-.5) for w,r in zip(ws,rows))
    return dict(seats=n,ordinary=known,gain=mean(delta(r,a) for r in rows),lowerMissing=lower,upperMissing=high,
        effective=sum(ws)**2/sum(w*w for w in ws),weightMean=mean(ws),
        normalized=sum(r['points']*w for r,w in zip(rows,ws))/sum(ws),uncertain=sum(r['uncertain'] for r in rows),
        eligible=sum(r['eligible'] for r in rows),observedModal=sum(r['observedModal'] for r in rows),
        expectedModal=sum(r['expectedModal'] for r in rows),touched=sum(bool(r['eligible']) for r in rows),
        couplingCeiling=known+mean((1-r['points'])*(1-r['retain'][a]*(.5 if r['uncertain'] else 1.)) for r in rows),
        supportCeiling=known+mean((1-r['points'])*bool(r['anyMixed'] or r['missing']) for r in rows))


def interval(rows,arm,seed):
    groups=defaultdict(list)
    for r in rows:groups[r['family']].append(delta(r,arm,True))
    strata=[[ (sum(v),len(v)) for k,v in groups.items() if k.startswith(s+'/')] for s in ('natural','scripted')]
    assert all(strata)
    rng=random.Random(seed);boot=[]
    for _ in range(10000):
        sampled=[x for group in strata for x in rng.choices(group,k=len(group))]
        boot.append(sum(s for s,_ in sampled)/sum(n for _,n in sampled))
    boot.sort()
    return [boot[249],boot[9749]]


def run():
    cfg=json.loads(PLAN.read_bytes())
    assert all(source.digest(ROOT/k)==h for k,h in cfg['pins'].items())
    OUT.mkdir(exist_ok=False)
    try:
        reports={}
        chosen=None
        for split in ('development','assessment'):
            rows=[]
            for b in cfg['assignments']:
                if b['split']!=split:continue
                for rel in b['paths']:
                    path=ROOT/rel
                    with gzip.open(path/'replay.json.gz','rt') as stream:game=json.load(stream)
                    assert game['white']==game['black']=='v7' and game['result'] in POINTS
                    assert game['timeControl']=={'baseSeconds':180,'incrementSeconds':2}
                    for i,s in enumerate(SIDES):
                        with gzip.open(path/(s+'.jsonl.gz'),'rt') as stream:logs=list(map(json.loads,stream))
                        rows.append(load_game(path,i,game,logs)|dict(seed=b['seed'],family=b['family']))
            source.write(OUT/(split+'-seats.json'),rows)
            assert sum(r['points'] for r in rows)==len(rows)/2
            if split=='development':
                scores={a:stats(rows,a) for a in ARMS}
                chosen=max(ARMS,key=lambda a:scores[a]['lowerMissing'])
                source.write(OUT/'locked.json',dict(chosen=chosen,development=scores))
                reports[split]=scores
                continue
            assert json.loads((OUT/'locked.json').read_bytes())['chosen']==chosen
            a=chosen;report=stats(rows,a)
            report['paired95']=interval(rows,a,cfg['bootstrap'])
            report['colors']={s:stats([r for r in rows if r['seat']==s],a) for s in SIDES}
            report['starts']={s:stats([r for r in rows if r['family'].startswith(s+'/')],a) for s in ('natural','scripted')}
            success=(report['lowerMissing']>=.03 and report['paired95'][0]>0 and report['effective']>=.6*len(rows)
                     and all(v['lowerMissing']>0 for v in report['colors'].values()) and report['uncertain']<=.02*len(rows))
            reports[split]=report
        source.write(OUT/'result.json',dict(chosen=chosen,qualifies=success,reports=reports,
                    protocol=source.digest(PLAN),locked=source.digest(OUT/'locked.json')))
    except BaseException as e:
        source.write(OUT/'failure.json',dict(error=repr(e)));raise


if __name__=='__main__':
    if sys.argv[1:]==['register']:register()
    elif not sys.argv[1:]:run()
    else:raise SystemExit('use register or no arguments')

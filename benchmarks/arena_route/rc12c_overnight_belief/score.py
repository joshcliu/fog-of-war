"""Estimate opponent-stratified effects, resampling an opening with both seats and all arms together."""
from collections import Counter
import random
from statistics import fmean

ARMS = ('stock','diverse','softer','both')
WEIGHTS = {'v10-rc19':.5,'v9-rc3':.25,'v8-rc2':.25}


def contrasts(means):
    stock, diverse, softer, both = means
    return (diverse-stock,softer-stock,both-stock,
            (diverse-stock+both-softer)/2,(softer-stock+both-diverse)/2,
            both+stock-softer-diverse)


def grade(rows, specs, samples=12000):
    keys = {(r['panel'],r['arm'],r['pair'],r['color']):r for r in rows}
    expected = {(op,a,i,c) for op,s in specs.items() for a in ARMS for i in range(s['pairs']) for c in ('white','black')}
    if len(keys)!=len(rows) or keys.keys()!=expected:
        raise ValueError('Repeated or missing end point')
    rng = random.Random(192601)
    labels = (*ARMS[1:],'rootDiversityMain','softerBeliefMain','interaction')
    field_boot = [[0.]*samples for _ in labels]
    field = [0.]*len(labels)
    panels = {}
    for op,spec in specs.items():
        weight = WEIGHTS[op]
        arm_rows = {a:[keys[op,a,p,c] for p in range(spec['pairs']) for c in ('white','black')] for a in ARMS}
        stats = {}
        for a,rs in arm_rows.items():
            diagnostics = Counter()
            for r in rs: diagnostics.update(r.get('diagnostics',{}))
            stats[a] = dict(games=len(rs),points=sum(r['points'] for r in rs),byColor={
                c:sum(r['points'] for r in rs if r['color']==c) for c in ('white','black')},
                wins=sum(r['points']==1 for r in rs),draws=sum(r['points']==.5 for r in rs),
                minClock=min(r['candidateClock'] for r in rs),diagnostics=dict(diagnostics))
        vectors = [tuple((rs[i]['points']+rs[i+1]['points'])/2 for rs in arm_rows.values())
                   for i in range(0,2*spec['pairs'],2)]
        effects = contrasts([fmean(col) for col in zip(*vectors)])
        pair_effects = [contrasts(v) for v in vectors]
        distribution = [[] for _ in labels]
        for j in range(samples):
            block = rng.choices(pair_effects,k=len(pair_effects))
            for k,col in enumerate(zip(*block)):
                value = fmean(col)
                distribution[k].append(value)
                field_boot[k][j] += weight*value
        for k,e in enumerate(effects): field[k]+=weight*e
        panels[op]=dict(arms=stats,effects={l:dict(mean=e,interval95=interval(b))
                            for l,e,b in zip(labels,effects,distribution)})
    candidates = []
    measures = {}
    for k,label in enumerate(labels):
        b=sorted(field_boot[k])
        measures[label]=dict(mean=field[k],interval95=interval(b),adjustedLower=b[int(samples*.05/3)])
        if label not in ARMS: continue
        lead = panels['v10-rc19']['arms'][label]
        if (measures[label]['adjustedLower']>0 and lead['points']>=.6*lead['games']
                and panels['v10-rc19']['effects'][label]['mean']>0
                and all(panels[o]['effects'][label]['mean']>=-.05 for o in ('v9-rc3','v8-rc2'))
                and all(p['arms'][label]['minClock']>=10 for p in panels.values())):
            candidates.append(label)
    winner = None
    if candidates:
        winner = max(candidates, key=lambda a: (measures[a]['mean'], a != 'both', -ARMS.index(a)))
    return dict(games=len(rows),panels=panels,fieldEffects=measures,selected=winner,
                decision='fresh independent confirmation required' if winner else 'no challenger qualified')


def interval(values):
    v=sorted(values)
    return [v[int(.025*len(v))],v[max(0,int(.975*len(v))-1)]]


def test_grade():
    specs={op:{'pairs':2} for op in WEIGHTS}
    rows=[dict(panel=op,arm=a,pair=i,color=c,points=int(a in ('diverse','both')),candidateClock=60)
          for op in specs for a in ARMS for i in range(2) for c in ('white','black')]
    test=grade(rows,specs,120)
    if (test['selected'],test['fieldEffects']['interaction']['mean'],test['fieldEffects']['rootDiversityMain']['mean'])!=('diverse',0.,1.):
        raise ValueError('Factorial grading check failed')
    try:
        grade(rows+rows[:1],specs,120)
    except ValueError:
        return
    raise ValueError('Duplicate slot accepted')


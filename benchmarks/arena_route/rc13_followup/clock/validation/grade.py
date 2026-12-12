"""Score frozen clock arms, clustering both seats and both field arms by seed pair."""
from collections import Counter
from random import Random
from statistics import mean


COLORS = ('white', 'black')


def tally(rows):
    scores = [r['points'] for r in rows]
    return dict(games=len(scores), points=sum(scores), wins=scores.count(1), draws=scores.count(.5),
                losses=scores.count(0), byColor={c:sum(r['points'] for r in rows if r['color']==c) for c in COLORS})


def distribution(values, rng, draws):
    n = len(values)
    return [sum(rng.choices(values, k=n))/n for _ in range(draws)]


def estimate(value, boot):
    ordered = sorted(boot)
    n = len(ordered)
    return {'mean':value, 'paired95':[ordered[int(.025*n)], ordered[int(.975*n)-1]]}


def grade(rows, plan, draws=20000):
    indexed = {(r['panel'],r['arm'],r['pair'],r['color']):r for r in rows}
    specs = plan['panels']
    expected = {(op,arm,p,c) for op,spec in specs.items() for arm in spec['arms']
                for p in range(spec['pairs']) for c in COLORS}
    if len(indexed)!=len(rows) or indexed.keys()!=expected:
        raise ValueError('Duplicate or incomplete schedule')
    rng = Random(372118)
    results = {}
    field_draws = [0.]*draws
    field_point_delta = 0.
    for op, spec in specs.items():
        direct = op=='direct'
        result = {'arms':{}}
        for arm in spec['arms']:
            armrows = [indexed[op,arm,p,c] for p in range(spec['pairs']) for c in COLORS]
            result['arms'][arm] = tally(armrows)
            wins = [sum(r['points']==1. for r in armrows[i:i+2])/2 for i in range(0,len(armrows),2)]
            result['arms'][arm]['winRate'] = estimate(mean(wins),distribution(wins,rng,draws))
        for metric in ('points','wins'):
            def value(arm,p,c):
                pts = indexed[op,arm,p,c]['points']
                return pts if metric=='points' else float(pts==1.)
            groups = [mean(value('plus',p,c) - (0. if direct else value('stock',p,c)) for c in COLORS)
                      for p in range(spec['pairs'])]
            boots = distribution(groups,rng,draws)
            result[metric] = estimate(mean(groups),boots)
            if not direct and metric=='points':
                weight = plan['fieldWeights'][op]
                field_point_delta += weight*mean(groups)
                field_draws = [a+weight*b for a,b in zip(field_draws,boots)]
        results[op] = result
    direct = results['direct']['points']
    field = estimate(field_point_delta,field_draws)
    smallest_bank = min(r['candidateClock'] for r in rows)
    if (direct['mean']>=.52 and direct['paired95'][0]>.5 and field['mean']>=.02 and field['paired95'][0]>0
            and results['v10-rc19']['points']['paired95'][0]>-.05
            and all(results[op]['points']['mean']>=-.05 for op in ('v9-rc3','v8-rc2')) and smallest_bank>=10):
        decision = 'clock improvement supported'
    elif direct['paired95'][1]<.5 or field['paired95'][1]<0:
        decision = 'evidence against the half-second clock'
    else:
        decision = 'mixed or inconclusive'
    return dict(decision=decision,panels=results,fieldPointsDelta=field,minCandidateBank=smallest_bank,
                v10AtLeast70PercentOutright=results['v10-rc19']['arms']['plus']['winRate']['mean']>=.7)


def self_test(plan):
    test = {**plan,'panels':{op:{**spec,'pairs':2} for op,spec in plan['panels'].items()}}
    for score,label in [(.5,'mixed or inconclusive'),(1.,'clock improvement supported'),
                        (0.,'evidence against the half-second clock')]:
        rows = [dict(panel=op,arm=arm,pair=p,color=c,points=score if arm=='plus' else .5,candidateClock=60)
                for op,s in test['panels'].items() for arm in s['arms'] for p in range(2) for c in COLORS]
        result = grade(rows,test,80)
        if result['decision']!=label or result['fieldPointsDelta']['mean']!=score-.5:
            raise ValueError('Grade fixture failed')

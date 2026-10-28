"""Post-hoc labels and family-clustered diagnostic gates, never bot inputs."""
import math
import random
import statistics


def fingerprint(fen):
    value = 14695981039346656037
    for byte in fen.encode():
        value = ((value ^ byte) * 1099511628211) & ((1 << 64) - 1)
    return format(value, 'x')


def interval(values, seed=798075, draws=4000):
    if len(values) < 2:
        return None
    rng = random.Random(seed)
    means = sorted(statistics.mean(rng.choices(values, k=len(values))) for _ in range(draws))
    return [means[int(.025*draws)], means[int(.975*draws)]]


def grouped(rows, key):
    groups = {}
    for row in rows:
        groups.setdefault(row['family'], []).append(row[key])
    return [statistics.mean(groups[k]) for k in sorted(groups)]


def summarize(cases, complete=False):
    rows = [r for c in cases for r in c['rows']]
    predictions = [r for c in cases for r in c['predictions']]
    informative = [r for r in rows if r['valid'] and r['states'] > 256]
    report = {'complete':complete, 'cases':len(cases), 'queries':len(rows),
        'validQueries':sum(r['valid'] for r in rows), 'informativeQueries':len(informative),
        'informativeFamilies':len({r['family'] for r in informative}),
        'predictionMoves':len(predictions), 'strengthGames':0, 'strengthEvidence':False,
        'qualification':'Archived diagnostic cohort; not an untouched future strength test. No fit or threshold tuning.'}
    report['trueInSharedSupportQueries']=sum(r.get('trueInSharedSupport',False) for r in rows)
    report['informativeWithTrueSupport']=sum(r.get('trueInSharedSupport',False) for r in informative)
    for name in ('baseline','legacy','uniqueWeighted','uniqueUniform'):
        values = grouped(informative, name+'Hit')
        report[name+'Hit'] = statistics.mean(values) if values else None
        report[name+'Distinct'] = statistics.mean(r[name+'Distinct'] for r in informative) if informative else None
    for label, other in [('vsBaseline','baseline'),('vsUniformTracker','uniqueUniform')]:
        comparison = [{**r, 'difference':r['uniqueWeightedHit']-r[other+'Hit']} for r in informative]
        values = grouped(comparison, 'difference')
        report[label] = {'mean':statistics.mean(values) if values else None, 'paired95':interval(values)}
    if predictions:
        a = grouped(predictions,'modeledNll'); b = grouped(predictions,'uniformNll')
        difference = [x-y for x,y in zip(a,b)]
        report['movePrediction'] = {'modeledNll':statistics.mean(a), 'uniformNll':statistics.mean(b),
            'relativeReduction':1-statistics.mean(a)/statistics.mean(b), 'pairedDifference95':interval(difference)}
    times = sorted(r['uniqueWeightedSeconds'] for r in rows if r['valid'])
    report['proposalP95Seconds'] = times[min(len(times)-1, math.ceil(.95*len(times))-1)] if times else None
    report['validFraction'] = report['validQueries']/len(rows) if rows else 0
    report['mechanismGatePassed'] = gate(report)
    return report


def gate(r):
    if not r['complete'] or r['cases'] != 24 or r['informativeQueries'] < 24 or r['informativeFamilies'] < 6:
        return False
    p = r.get('movePrediction', {})
    a,b = r.get('vsBaseline',{}),r.get('vsUniformTracker',{})
    return bool(r['validFraction'] >= .9 and r.get('proposalP95Seconds') is not None
        and r['proposalP95Seconds'] <= .035
        and p.get('relativeReduction',0) >= .05 and p.get('pairedDifference95')
        and p['pairedDifference95'][1] < 0
        and a.get('mean') is not None and a['mean'] >= .02 and a.get('paired95') and a['paired95'][0] > 0
        and b.get('paired95') and b['paired95'][0] > 0)

"""Paired estimates use each policy seed as one unit, including both colors."""
import random
from statistics import fmean


def analyze(rows, spec, draws=20000):
    colors = ('white','black')
    arms = ('white','stock')
    n = spec['pairs']
    items = {(r['arm'],r['pair'],r['color']):r for r in rows}
    expected = {(a,i,c) for a in arms for i in range(n) for c in colors}
    if len(rows)!=len(items) or expected!=items.keys():
        raise ValueError('Incomplete matched endpoints')
    def pt(a,i,c):
        return items[a,i,c]['points']
    metrics=[]
    for i in range(n):
        diffs=[pt('white',i,c)-pt('stock',i,c) for c in colors]
        metrics.append((*diffs,fmean(diffs),fmean(pt('white',i,c) for c in colors),
                        fmean(pt('stock',i,c) for c in colors)))
    names=('whiteGain','blackGain','overallGain','candidateRate','stockRate')
    bootstrap=[[] for _ in names]
    rng=random.Random(405301)
    for _ in range(draws):
        for col,values in zip(bootstrap,zip(*rng.choices(metrics,k=n))):
            col.append(fmean(values))
    effects={}
    for name, col, sample in zip(names,zip(*metrics),bootstrap):
        sample.sort()
        effects[name]={'mean':fmean(col),'ci95':[sample[int(draws*.025)],sample[int(draws*.975)-1]]}
    scores={}
    for a in arms:
        subset=[r for r in rows if r['arm']==a]
        scores[a]={c:sum(pt(a,i,c) for i in range(n)) for c in colors}
        scores[a].update(points=sum(r['points'] for r in subset),games=len(subset),
                wins=sum(r['points']==1 for r in subset),draws=sum(r['points']==.5 for r in subset),
                losses=sum(r['points']==0 for r in subset),minBank=min(r['candidateClock'] for r in subset))
    return dict(scores=scores,effects=effects,whiteReplicated=effects['whiteGain']['ci95'][0]>0,
                beatsV10=effects['candidateRate']['ci95'][0]>.5,atLeast60=effects['candidateRate']['mean']>=.6)


"""Estimate all differences within shared opening-seed pairs."""
from statistics import mean
import random

ARMS=('stock','clock','adaptive','both')
COLORS=('white','black')


def estimate(pair_values):
    rng=random.Random(346112)
    n=len(pair_values)
    samples=sorted(sum(rng.choices(pair_values,k=n))/n for _ in range(10000))
    return dict(mean=mean(pair_values),paired95=[samples[249],samples[9749]])


def summarize(rows, pair_counts):
    result={}
    for op, count in pair_counts.items():
        arms={}
        for arm in ARMS:
            cell=[rows[op,p,c,arm] for p in range(count) for c in COLORS]
            scores=[r['points'] for r in cell]
            arms[arm]=dict(games=len(cell),wins=scores.count(1.),draws=scores.count(.5),losses=scores.count(0.),
                points=sum(scores),white=sum(scores[::2]),black=sum(scores[1::2]),minimumBank=min(r['candidateClock'] for r in cell))
        effects={}
        for metric in ('points','wins'):
            by_arm={}
            for arm in ARMS:
                def outcome(p,c):
                    value=rows[op,p,c,arm]['points']
                    return float(value==1.) if metric=='wins' else value
                by_arm[arm]=[mean(outcome(p,c) for c in COLORS) for p in range(count)]
                arms[arm][metric+'Interval']=estimate(by_arm[arm])['paired95']
            effects[metric]={arm+'MinusStock':estimate([a-b for a,b in zip(by_arm[arm],by_arm['stock'])]) for arm in ARMS[1:]}
            cells=list(zip(*(by_arm[arm] for arm in ARMS)))
            effects[metric].update(clockMain=estimate([(c-s+b-m)/2 for s,c,m,b in cells]),
                attackMain=estimate([(m-s+b-c)/2 for s,c,m,b in cells]),
                interaction=estimate([b-c-m+s for s,c,m,b in cells]))
        result[op]=dict(arms=arms,effects=effects)
    return result


def select(result):
    eligible=[]
    for arm in ARMS[1:]:
        ten,nine,eight=(result[k]['arms'] for k in ('v10-rc19','v9-rc3','v8-rc2'))
        t=ten[arm]
        if (t['wins']>=32 and t['points']>=33 and t['wins']>ten['stock']['wins'] and t['points']>ten['stock']['points']
                and nine[arm]['points']>=max(14,nine['stock']['points']) and eight[arm]['points']>=max(16,eight['stock']['points'])
                and min(cell[arm]['minimumBank'] for cell in (ten,nine,eight))>=10):
            eligible.append(arm)
    if not eligible:return None
    return max(eligible,key=lambda a:(ten[a]['wins'],min(nine[a]['points'],eight[a]['points']),-ARMS.index(a)))

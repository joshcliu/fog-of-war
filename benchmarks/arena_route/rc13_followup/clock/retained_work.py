"""Compare carry from earlier turns on complete, color-reversed clock-study pairs."""
import gzip
import json
from pathlib import Path
import sys
import numpy as np


def paired_phase(arm, pair, games, lo, hi):
    seats = []
    denominators = []
    for color, opposite in (('white','black'),('black','white')):
        ours = games[f'{arm}-{pair:03d}-{color}']['candidate']['carry'][lo-1:hi]
        stock = games[f'{arm}-{pair:03d}-{opposite}']['opponent']['carry'][lo-1:hi]
        n = min(len(ours),len(stock))
        if not n:
            return None
        denominators.append(n)
        metrics = []
        for values in (ours[:n],stock[:n]):
            counts = np.array([v[0] for v in values])
            metrics.append([np.mean(counts>=1),np.mean(counts),np.mean(counts>=8),
                            np.mean([v[1] for v in values])])
        seats.append(metrics)
    return np.mean(seats,axis=0),sum(denominators)


def summarize(arm, pairs, games, lo, hi):
    complete = [paired_phase(arm,p,games,lo,hi) for p in pairs]
    included = [m for m in complete if m is not None]
    if not included:
        return {'pairs':0,'noCommonTurns':len(complete)}
    metrics = np.array([m[0] for m in included])
    delta = metrics[:,0,:]-metrics[:,1,:]
    result = dict(pairs=len(included),noCommonTurns=len(complete)-len(included),
                  decisionsPerPolicy=sum(m[1] for m in included), metrics={})
    rng = np.random.default_rng(2780031)
    draws = rng.integers(len(metrics),size=(10000,len(metrics)))
    for i,label in enumerate(('atLeastOne','meanPaths','atLeastEight','emptyRate')):
        values = dict(challenger=float(metrics[:,0,i].mean()),stock=float(metrics[:,1,i].mean()),
                      difference=float(delta[:,i].mean()))
        if len(included)>=2 and np.ptp(delta[:,i])>0:
            values['interval']=np.quantile(delta[:,i][draws].mean(axis=1),[.025,.975]).tolist()
        elif label != 'meanPaths':
            # A paired bootstrap would give a zero-width interval. Bound the mass
            # of unseen, differing pairs and allow their mean effect anywhere in [-1,1].
            unseen = 1-.025**(1/len(included))
            center = values['difference']*(1-unseen)
            values['constantSampleSensitivity']=[center-unseen,center+unseen]
        result['metrics'][label]=values
    return result


def main(snapshot):
    games=snapshot['games']
    paired=[p for p in range(100) if all(f'{a}-{p:03d}-{s}' in games
            for a in ('T2','T3') for s in ('white','black'))]
    return dict(completeFourSeatPairs=len(paired),excluded=snapshot['excluded'],
                pairedIds=paired, cohorts={name:{a:{phase:summarize(a,pairs,games,*bounds)
                for phase,bounds in [('opening',(2,11)),('middle',(12,26))]} for a in ('T2','T3')}
                for name,pairs in [('development',[p for p in paired if p<10]),
                                   ('validation',[p for p in paired if p>=10])]})


if __name__=='__main__':
    source=Path(sys.argv[1])
    raw=source.read_bytes()
    print(json.dumps(main(json.loads(gzip.decompress(raw) if source.suffix=='.gz' else raw)),indent=2))

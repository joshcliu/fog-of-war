"""Game-equal prediction metrics and a paired group bootstrap; no model imports."""
from collections import defaultdict

import numpy as np


def probability_metrics(probabilities, label):
    p = np.asarray(probabilities,dtype=np.float64)
    if p.ndim != 1 or not len(p) or not 0 <= label < len(p):
        raise ValueError('Invalid action label or distribution shape')
    if not np.isfinite(p).all() or (p <= 0).any() or abs(p.sum()-1)>2e-6:
        raise ValueError('Invalid action probabilities')
    # Equal-probability actions receive fractional top-k credit. This avoids
    # giving a uniform baseline an arbitrary advantage from UCI sorting.
    larger = int((p>p[label]).sum()); ties = int((p==p[label]).sum())
    top = lambda k: float(np.clip((min(k,len(p))-larger)/ties,0,1))
    target = np.zeros_like(p); target[label] = 1
    maxima = p == p.max()
    return dict(loss=float(-np.log(p[label])),brier=float(((p-target)**2).sum()),
                top1=top(1),top5=top(5),confidence=float(p.max()),
                correct=float(maxima[label]/maxima.sum()))


def summarize(records):
    """Each eligible game has equal mass; then each matching decision within it."""
    if not records:
        raise ValueError('Empty evaluation subset')
    by_game = defaultdict(list)
    for row in records: by_game[row['game']].append(row)
    weight = {game:1/(len(by_game)*len(rows)) for game,rows in by_game.items()}
    report = dict(games=len(by_game),decisions=len(records),
                  groups=len({r['group'] for r in records}))
    for key in ('loss','brier','top1','top5'):
        report[key] = float(sum(weight[r['game']]*r[key] for r in records))
    ece = 0.
    for i in range(10):
        part = [r for r in records if min(9,int(10*r['confidence']))==i]
        ece += abs(sum(weight[r['game']]*(r['confidence']-r['correct']) for r in part))
    report['top1Ece10'] = float(ece)
    return report


def paired_gain(candidate, baseline, seed=83910003, replicates=10000):
    if len(candidate)!=len(baseline) or not candidate:
        raise ValueError('Incomplete paired prediction records')
    groups = defaultdict(dict)
    for c,b in zip(candidate,baseline,strict=True):
        if any(c[k]!=b[k] for k in ('game','decision','group','split','family','capture')):
            raise ValueError('Misaligned prediction pairs')
        groups[c['group']].setdefault(c['game'],[]).append(b['loss']-c['loss'])
    # Cluster resampling retains every game and both colors in a group. Use a
    # ratio of sums to preserve the declared equal-game, not equal-group target.
    sums = []; counts = []
    for key in sorted(groups):
        games = groups[key]; sums.append(sum(np.mean(x) for x in games.values())); counts.append(len(games))
    if len(sums)<2:
        raise ValueError('At least two independent groups are required')
    sums,counts = np.asarray(sums),np.asarray(counts)
    rng = np.random.default_rng(seed)
    indexes = rng.integers(len(sums),size=(replicates,len(sums)))
    samples = sums[indexes].sum(1)/counts[indexes].sum(1)
    lo,hi = np.quantile(samples,[.025,.975])
    gain = float(sums.sum()/counts.sum())
    baseline_loss = summarize(baseline)['loss']
    return dict(absoluteGain=gain,relativeGain=gain/baseline_loss if baseline_loss else 0.,
                paired95=[float(lo),float(hi)],groups=len(groups),replicates=replicates,seed=seed)


def prediction_gate(candidate, baselines):
    if set(baselines)!={'uniform','native'}:
        raise ValueError('Both predeclared baselines are required')
    slices = {'overall':lambda r:True, 'quiet':lambda r:not r['capture'],
              'capture':lambda r:r['capture']}
    for split in ('test-group','test-family'):
        slices[split] = lambda r,s=split:r['split']==s
        for capture in (False,True):
            slices[split+('/capture' if capture else '/quiet')] = lambda r,s=split,c=capture:r['split']==s and r['capture']==c
    for family in sorted({r['family'] for r in candidate}):
        slices['family/'+family] = lambda r,f=family:r['family']==f
    comparisons = {}; passed = True
    for name,base in baselines.items():
        overall = paired_gain(candidate,base)
        comparisons[name] = dict(overall=overall,subsets={})
        passed &= overall['relativeGain']>=.05 and overall['paired95'][0]>0
        for label,selected in slices.items():
            c = summarize([r for r in candidate if selected(r)])
            b = summarize([r for r in base if selected(r)])
            okay = c['loss']<=b['loss']
            comparisons[name]['subsets'][label] = dict(candidate=c,baseline=b,noRegression=okay)
            passed &= okay
    return dict(passed=bool(passed),comparisons=comparisons,strengthEvidence=False)

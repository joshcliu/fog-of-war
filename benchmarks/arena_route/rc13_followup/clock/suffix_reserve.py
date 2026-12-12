"""Minimum future clock liability on a fixed recorded game at 180+2."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys

import simulator


def lower_bounds(costs, floor=5., increment=2.):
    following = 0.
    bounds = []
    for c in reversed(costs):
        following = c + max(floor, following - increment)
        bounds.append(following)
    return bounds[::-1]


def critical_run(costs, start):
    total = 0.
    peak = float('-inf')
    end = start
    for j in range(start,len(costs)):
        total += costs[j]
        need = 5. + total - 2. * (j-start)
        if need > peak:
            peak, end = need, j
    return peak, end


def starts(moves, policy, efficiency):
    bank = 180.
    values = []
    for m in moves:
        values.append(bank)
        cost = m['total']
        if m['hadSearch']:
            available = simulator.budget(policy,m['n'],bank,m['belief'],m['setup'])
            cost += available * efficiency[m['phase']] - m['refine']
        bank -= cost
        if bank <= 0:
            break
        bank += 2.
    return values


def panel(games, efficiency, policy):
    records = {}
    counts = Counter()
    for key, moves, failure in games:
        if failure:
            raise ValueError(('Worker failure',key))
        banks = starts(moves,policy,efficiency)
        name = '/'.join(map(str,key))
        thresholds = {str(t):next((i for i,v in enumerate(banks) if v<=t),None) for t in (35,25,15)}
        counts['games'] += 1
        for t,i in thresholds.items():
            if i is not None:
                counts['crossed'+t] += 1
        observations = {}
        for seconds in (0.,.5):
            costs = [m['total'] - m['refine'] + seconds * m['hadSearch'] for m in moves]
            if min(costs)<0:
                raise ValueError(('Negative non-refinement cost',key))
            bounds = lower_bounds(costs)
            first = next((i for i,v in enumerate(banks) if v < bounds[i]),None)
            observations[str(seconds)] = {}
            for label, i in {**thresholds,'firstIrreversible':first}.items():
                if i is None:
                    continue
                need, end = critical_run(costs,i)
                if abs(need-bounds[i])>1e-8:
                    raise ValueError('Forward and backward clock computations disagree')
                if banks[i] < need:
                    counts[f'below-{seconds}-{label}'] += 1
                observations[str(seconds)][label] = dict(turn=i+1, bank=banks[i], required=need,
                    slack=banks[i]-need, turnsThroughTrough=end-i+1,
                    charged=sum(costs[i:end+1]),belief=sum(m['belief'] for m in moves[i:end+1]))
        if any(observations.values()):
            records[name]=observations
    return dict(counts=counts, games=records)


def main(model, archive, stress):
    efficiency = json.loads(model.read_text())['phasesEfficiency']
    games,excluded = simulator.read([archive])
    stressed,excluded_stress = simulator.read([stress])
    panels = {'RC12-v10':stressed}
    for opponent in ('v10','v9','v8'):
        panels['A3-'+opponent]=[r for r in games if r[0][:2] == ('attack-confirm-'+opponent,'A3')]
    if [len(x) for x in panels.values()] != [190,200,100,99]:
        raise ValueError('Unexpected panel size')
    return dict(arms={name:{p:panel(rows,efficiency,simulator.POLICIES[p]) for p in ('T2','T3')}
                      for name,rows in panels.items()}, excluded={**excluded,**excluded_stress},
                sha256={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in (model,archive,stress)})


if __name__=='__main__':
    dest,*inputs = map(Path,sys.argv[1:])
    out = main(*inputs)
    with dest.open('x') as f:
        json.dump(out,f,allow_nan=False)
    print(json.dumps({name:{arm:d['counts'] for arm,d in a.items()} for name,a in out['arms'].items()}))

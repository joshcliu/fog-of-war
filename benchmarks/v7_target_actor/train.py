"""Paired on-policy REINFORCE using independently sampled games in the same opening and color."""
from collections import defaultdict
import math
from statistics import mean

from benchmarks.v7_target_actor.policy import DIM


def update(weights, rows):
    cells = defaultdict(list)
    for row in rows:
        if row['arm'] != 'training' or row['forfeit']:
            raise ValueError('unusable training batch')
        cells[row['block'],row['color']].append(row)
    gradient = [0.]*DIM
    for group in cells.values():
        assert len(group)==2 and {r['replicate'] for r in group}=={0,1}
        a,b = group
        assert a['whiteSeed']!=b['whiteSeed'] and a['blackSeed']!=b['blackSeed']
        for i in range(DIM):
            gradient[i] += (a['points']-b['points'])*(a['trajectoryScore'][i]-b['trajectoryScore'][i])/(2*len(cells))
    # Bound the movement of the policy between rounds. No selection on training scores.
    scale = min(4., .8/max(math.hypot(*gradient),1e-12))
    new = [w+scale*g for w,g in zip(weights,gradient,strict=True)]
    return new, dict(gradient=gradient, stepScale=scale, games=len(rows),
                     points=sum(r['points'] for r in rows), meanChanges=mean(r['changes'] for r in rows))

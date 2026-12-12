"""Logged exploration and fitted one-decision policy improvement against the frozen target."""
import math
import random
from statistics import mean

import numpy as np


def propose(menu, native, seed):
    """All other legal moves have support. Two draws out of three favor plausible alternatives."""
    ranked = sorted((m for m in menu if m != native), key=lambda m: (-menu[m][1], m))
    if not ranked:
        return None, {}
    top = ranked[:4]
    weights = {m: 1/(3*len(ranked)) + (2/(3*len(top)) if m in top else 0.) for m in ranked}
    assert math.isclose(sum(weights.values()), 1.)
    selected = random.Random(seed).choices(ranked, weights=list(weights.values()), k=1)[0]
    return selected, weights


def features(row):
    a, b = (row['menu'][row[key]] for key in ('alternative', 'native'))
    delta = np.array(a) - np.array(b)
    color = 1 if row['side'] == 0 else -1
    return np.r_[1., delta, color, color*delta]


def fit(rows):
    assert rows and all(r['split'] == 'development' for r in rows)
    x = np.stack([features(r) for r in rows])
    y = np.array([mean(r['winDifference']) for r in rows])
    penalty = np.eye(x.shape[1]) * 4.
    return np.linalg.solve(x.T @ x + penalty, x.T @ y)


def evaluate(rows, coeff, seed):
    blocks = {}
    switches = improved = worsened = 0
    wins = {'learned': 0, 'native': 0}
    scored = 0
    for r in rows:
        assert r['split'] == 'held-out'
        d = 0.
        if r['enrolled']:
            scored += 2
            switch = float(features(r) @ coeff) > 0.
            switches += int(switch)
            for rep, diff in zip(r['replicates'], r['winDifference'], strict=True):
                wins['native'] += rep['nativeWin']
                wins['learned'] += rep['alternativeWin'] if switch else rep['nativeWin']
                improved += int(switch and diff > 0.)
                worsened += int(switch and diff < 0.)
            d = mean(r['winDifference']) if switch else 0.
        blocks.setdefault(r['block'], {})[r['side']] = d
    assert all(set(pair) == {0, 1} for pair in blocks.values())
    ds = [mean(pair.values()) for pair in blocks.values()]
    rand = random.Random(seed)
    boot = sorted(mean(rand.choices(ds,k=len(ds))) for _ in range(10000))
    return dict(openings=len(ds), enrolledBranchStreams=scored, chosenAlternatives=switches,
                wins=wins, additionalWins=improved, surrenderedWins=worsened,
                scheduledWinRateGain=mean(ds), openingPaired95=[boot[249],boot[9749]],
                colorGain={c:mean(p[s] for p in blocks.values()) for s,c in enumerate(('white','black'))})

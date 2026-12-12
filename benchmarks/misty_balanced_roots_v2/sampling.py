"""Separate scoring/branch selection from the final randomized root draw.

The timeout fallback and completed strata use the SAME uniform proposal pool.
Conditional on that pool, both have identical marginal inclusion k/M. Scoring
and its completion decision cannot inspect the independent root-draw RNG.
"""
import math
from benchmarks.misty_balanced_roots.sampling import SamplingExpired, pool_size


def prepare(pool, actions, score, rng, check):
    m = len(pool)
    assert 64 <= m <= 256 and m % 32 == 0 and len(set(pool)) == m
    assert len(actions) >= 2 and list(actions) == sorted(set(actions))
    pilot = rng.sample(range(m), 8)
    cache = {}
    def value(action, index):
        check()
        key = (action, index)
        if key not in cache:
            v = score(action, pool[index])
            assert math.isfinite(v) and -1 <= v <= 1
            cache[key] = v
        check()
        return cache[key]
    means = {a: sum(value(a, i) for i in pilot)/8 for a in actions}
    best = sorted(actions, key=lambda a: (-means[a], a))[:2]
    gaps = [value(best[0], i)-value(best[1], i) for i in range(m)]
    order = sorted(range(m), key=lambda i: (gaps[i], pool[i]))
    width = m//4
    groups = [order[j:j+width] for j in range(0, m, width)]
    check()  # Complete-or-abort before the independent final sampling step.
    return groups, dict(poolWorlds=m, pilotWorlds=8, pilotBestActions=best,
        scoredQueries=len(cache), stratumSizes=[width]*4, stratumSamples=[8]*4,
        equalRootWeights=True)


def draw(pool, groups, rng):
    """No score/deadline-dependent rejection after observing the final draw."""
    if groups is None:
        return rng.sample(pool, 32)
    assert len(groups) == 4 and all(len(g) == len(pool)//4 for g in groups)
    assert sorted(i for g in groups for i in g) == list(range(len(pool)))
    selected = [pool[i] for group in groups for i in rng.sample(group, 8)]
    rng.shuffle(selected)
    assert len(set(selected)) == 32
    return selected

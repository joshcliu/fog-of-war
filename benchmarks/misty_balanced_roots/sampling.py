"""Equal-size action-gap strata, with uniform marginal root inclusion.

This is search allocation only. It never deletes or reweights persistent belief
states. Four equally sized groups each contribute eight distinct roots, so every
proposal world has conditional inclusion probability 32/M, regardless of scores.
"""
import math


class SamplingExpired(Exception):
    pass


def pool_size(size):
    return 32 * (min(size, 256) // 32)


def select(pool, actions, score, rng, check):
    """Only score eight pilot worlds and the pilot's two preferred actions."""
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

    means = {a: sum(value(a, i) for i in pilot) / 8 for a in actions}
    best = sorted(actions, key=lambda a: (-means[a], a))[:2]
    gaps = [value(best[0], i) - value(best[1], i) for i in range(m)]
    order = sorted(range(m), key=lambda i: (gaps[i], pool[i]))
    width = m // 4
    groups = [order[j:j+width] for j in range(0, m, width)]
    indexes = [i for group in groups for i in rng.sample(group, 8)]
    rng.shuffle(indexes)
    check()
    assert len(indexes) == len(set(indexes)) == 32
    return [pool[i] for i in indexes], dict(
        poolWorlds=m, pilotWorlds=8, pilotBestActions=best,
        scoredQueries=len(cache), stratumSizes=[width]*4,
        stratumSamples=[8]*4, equalRootWeights=True)

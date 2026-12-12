#!/usr/bin/env python3
"""Does a simple prior sharpen the belief's idea of the opponent king's square? Offline, on belief_check's output.

  python king_pool_fit.py E.txt [E.txt ...]

Input: T lines with the "K" and "KS" blocks of belief_check (CHECK_KING=1): per turn of a replayed game side, the
belief's weight on every square it gives the opponent's king, and the true square. The game sides are split in
two halves by a hash of the game id. On the fitting half a static table is counted (how often a king of that
side stood on each square at that stage of the game, with one extra count spread over the board), and two
exponents are chosen by grid for the pooled estimate

    q(square)  proportional to  (belief share + floor) ^ a  *  table(square) ^ b

to give the true square the highest mean log share. a = 1, b = 0 is the belief as it is; a alone is a
sharpening or flattening of it. Reported on the other half, by stage: the mean share and the mean log share
(nats) on the true square for the belief, for the best a alone, and for the best pair, with the same for the
table alone. A gain in mean log share is in the units of the truth-lift what-ifs (a lift of k on the king's
square adds up to log k). The two halves are then swapped and both test results are printed.
"""
import collections
import hashlib
import math
import sys

FLOOR = 1e-4
BANDS = [(0, 24), (24, 40), (40, 60), (60, 90), (90, 10**6)]


def read(paths):
    turns = []
    for path in paths:
        for line in open(path):
            t = line.split()
            if 'KS' not in t or 'K' not in t:
                continue
            k, ks = t.index('K'), t.index('KS')
            at = int(t[k + 7])
            if at < 0:
                continue
            shares = {}
            for item in t[ks + 1:]:
                sq, value = item.split(':')
                shares[int(sq)] = float(value)
            turns.append(dict(game=t[0], side=t[1], ply=int(t[2]), at=at, shares=shares))
    return turns


def half(game):
    return hashlib.md5(game.encode()).digest()[0] & 1


def table_of(turns):
    counts = collections.defaultdict(lambda: [1. / 64] * 64)
    for r in turns:
        counts[(r['side'], min(r['ply'] // 6, 20))][r['at']] += 1
    return {key: [c / sum(v) for c in v] for key, v in counts.items()}


def pooled(r, table, a, b):
    prior = table.get((r['side'], min(r['ply'] // 6, 20)), [1. / 64] * 64)
    weights = [(r['shares'].get(sq, 0.) + FLOOR) ** a * prior[sq] ** b for sq in range(64)]
    total = sum(weights)
    return weights[r['at']] / total


def score(turns, table, a, b):
    values = [pooled(r, table, a, b) for r in turns]
    n = max(len(values), 1)
    return sum(values) / n, sum(math.log(v) for v in values) / n


def run(fit, test, label):
    table = table_of(fit)
    grid_a = [0.5, 0.7, 0.85, 1., 1.15, 1.3, 1.5, 2.]
    grid_b = [0., 0.1, 0.2, 0.3, 0.5, 0.75, 1.]
    best_a = max(grid_a, key=lambda a: score(fit, table, a, 0.)[1])
    best = max(((a, b) for a in grid_a for b in grid_b), key=lambda ab: score(fit, table, *ab)[1])
    print(f'\n{label}: fitted on {len(fit)} turns of {len({(r["game"], r["side"]) for r in fit})} game sides, '
          f'tested on {len(test)} turns of {len({(r["game"], r["side"]) for r in test})}; best a alone {best_a}, best pair a {best[0]} b {best[1]}')
    print('  stage (ply)    turns | belief: share, log | a alone: share, log | pooled: share, log (gain in nats) | table alone: share, log')
    groups = [(f'{lo}-{hi - 1}' if hi < 10**6 else f'{lo}+', [r for r in test if lo <= r['ply'] < hi]) for lo, hi in BANDS] + [('all', test)]
    for name, group in groups:
        if not group:
            continue
        base, sharp, pool, alone = (score(group, table, 1., 0.), score(group, table, best_a, 0.), score(group, table, *best),
                                    score(group, table, 0., 1.))
        print(f'  {name:12s} {len(group):6d} | {100 * base[0]:5.1f}% {base[1]:+6.3f} | {100 * sharp[0]:5.1f}% {sharp[1]:+6.3f} | '
              f'{100 * pool[0]:5.1f}% {pool[1]:+6.3f} ({pool[1] - base[1]:+.3f}) | {100 * alone[0]:5.1f}% {alone[1]:+6.3f}')


def main():
    turns = read(sys.argv[1:])
    if not turns:
        sys.exit('no KS block found (belief_check with CHECK_KING=1)')
    first = [r for r in turns if half(r['game']) == 0]
    second = [r for r in turns if half(r['game']) == 1]
    print(f'{len(turns)} turns; floor {FLOOR} on squares the belief does not hold')
    run(first, second, 'first half fits, second half tests')
    run(second, first, 'second half fits, first half tests')


if __name__ == '__main__':
    main()

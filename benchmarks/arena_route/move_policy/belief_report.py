#!/usr/bin/env python3
"""Summarise belief_check output: where the true board stands among the compatible boards.

By number of compatible boards: how often the true board is still tracked, its weight relative to an
even share (geometric mean), how often it is among the 32 or 256 heaviest boards, and for comparison
how often an even draw of 256 boards would contain it.

  python belief_report.py LABEL=check.txt [LABEL=check.txt ...]

With several files, a second table restricts each to the turns present in all of them.
"""
import collections
import math
import sys

BUCKETS = ((1, 100, 'up to 100'), (101, 10_000, '101 to 10k'), (10_001, 10 ** 9, 'over 10k'))


def load(path):
    rows, lost = {}, 0
    for line in open(path):
        t = line.split()
        if len(t) < 9:
            continue
        if t[2] == '-1':
            lost += 1
            continue
        rows[(t[0], t[1], int(t[2]))] = dict(boards=int(t[3]), found=t[4] == '1', lift=float(t[5]), rank=int(t[6]), effective=float(t[7]), seconds=float(t[8]),
                                             draws=[float(x) for x in t[9:13]] if len(t) >= 13 else None)
    return rows, lost


def table(label, rows):
    print(f'{label}: {len(rows)} turns')
    print(f"  {'compatible boards':18s}{'turns':>7s}{'true board tracked':>20s}{'weight vs even':>16s}{'in heaviest 32':>16s}{'in heaviest 256':>17s}"
          f"{'even draw of 256':>18s}{'median rank':>13s}{'median effective':>18s}")
    for low, high, name in BUCKETS + ((1, 10 ** 9, 'all'),):
        sub = [r for r in rows.values() if low <= r['boards'] <= high]
        if not sub:
            continue
        found = [r for r in sub if r['found']]
        lift = math.exp(sum(math.log(max(r['lift'], 1e-9)) for r in found) / max(len(found), 1))
        top32 = sum(r['found'] and r['rank'] < 32 for r in sub) / len(sub)
        top256 = sum(r['found'] and r['rank'] < 256 for r in sub) / len(sub)
        even = sum(min(1., 256 / r['boards']) for r in sub) / len(sub)
        ranks = sorted(r['rank'] for r in found)
        eff = sorted(r['effective'] for r in sub)
        line = (f"  {name:18s}{len(sub):7d}{100 * len(found) / len(sub):19.1f}%{lift:16.2f}{100 * top32:15.1f}%{100 * top256:16.1f}%{100 * even:17.1f}%"
                f"{ranks[len(ranks) // 2] if ranks else -1:13d}{eff[len(eff) // 2]:18.0f}")
        if all(r['draws'] for r in sub):
            line += '   drawn: ' + '  '.join(f"{label} {100 * sum(r['draws'][i] for r in sub) / len(sub):.1f}%"
                                         for i, label in enumerate(('256 sampled', '192 heaviest + 64', '512 sampled', '384 heaviest + 128')))
        print(line)


def main():
    runs = {}
    for item in sys.argv[1:]:
        label, path = item.split('=', 1)
        runs[label], lost = load(path)
        last = collections.defaultdict(float)
        for (game, side, _), r in runs[label].items():
            last[(game, side)] = max(last[(game, side)], r['seconds'])
        seconds = sorted(last.values())
        table(label, runs[label])
        print(f'  games in which no board fitted at some point: {lost}; update seconds per game side: median {seconds[len(seconds) // 2]:.1f}, '
              f'90th percentile {seconds[int(.9 * len(seconds))]:.1f}')
    if len(runs) > 1:
        shared = set.intersection(*(set(r) for r in runs.values()))
        print(f'\nturns present in every file: {len(shared)}')
        for label, rows in runs.items():
            table(label, {k: rows[k] for k in shared})


if __name__ == '__main__':
    main()

#!/usr/bin/env python3
"""How much of the search's prior sits on the true board? From the start-of-search board logs of labelled replays.

  python truth_prior.py LABEL=RUN [LABEL=RUN ...]

Each RUN/rows/*.boards.jsonl holds one line per search with up to 96 of the search boards (the true one always
among them when the search has it), each with its features; feature 12 is the board's share of the prior times the
number of boards (1 = an even share), feature 0 the engine's plausibility of the opponent's moves, feature 1 the
belief weight the board stands for, feature 2 whether it is new this search. By number of compatible boards:
how often the true board is a search board, the mean share of the prior on it (0 when absent), how often it has
the largest share logged, and its share relative to even (geometric mean, when present).
"""
import glob
import json
import math
import sys

BUCKETS = ((1, 100, 'up to 100'), (101, 10_000, '101 to 10k'), (10_001, 10 ** 12, 'over 10k'), (1, 10 ** 12, 'all'))


def main():
    for spec in sys.argv[1:]:
        label, run = spec.split('=', 1)
        rows = []
        for path in glob.glob(f'{run}/rows/*.boards.jsonl'):
            for line in open(path):
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                if r.get('final') or 'groups' not in r:
                    continue
                t, groups = r['truth'], max(1, r['groups'])
                share = r['x'][t][12] / groups if t >= 0 else 0.
                top = t >= 0 and all(r['x'][t][12] >= b[12] - 1e-12 for b in r['x'])
                rows.append((r['belief'], t >= 0, share, top, r['x'][t][12] if t >= 0 else None, groups,
                             r['x'][t][2] if t >= 0 else None, r['x'][t][0] if t >= 0 else None))
        print(f'{label}: {len(rows)} searches')
        for low, high, name in BUCKETS:
            sub = [x for x in rows if low <= x[0] <= high]
            if not sub:
                continue
            have = [x for x in sub if x[1]]
            lift = math.exp(sum(math.log(max(x[4], 1e-9)) for x in have) / max(len(have), 1))
            groups = sorted(x[5] for x in sub)
            fresh = sum(1 for x in have if x[6]) / max(len(have), 1)
            print(f"  {name:11s} {len(sub):5d} searches  true board a search board {100 * len(have) / len(sub):5.1f}%  mean prior on it {100 * sum(x[2] for x in sub) / len(sub):5.1f}%  "
                  f"largest share {100 * sum(x[3] for x in sub) / len(sub):5.1f}%  share vs even when present {lift:5.2f}  boards median {groups[len(groups) // 2]:4d}  "
                  f"new this search when present {100 * fresh:4.1f}%")


if __name__ == '__main__':
    main()

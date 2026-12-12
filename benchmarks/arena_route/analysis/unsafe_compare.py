#!/usr/bin/env python3
"""King-attack replay set: how often does each build's reply leave the king capturable, against a baseline build?

  python unsafe_compare.py CASES.jsonl.gz BASE_RUN RUN [RUN ...]

Each run is a folder written by silent_check_suite/replay.py on the same cases (positions from recorded arena
games in which the mover's king is attacked by a man it cannot see). For every RUN, on the positions both it
and the baseline replayed without error: share of unsafe replies for each, the difference with a paired
bootstrap interval, the same within the positions where material was within two points (the games still to
be decided), and how many replies were made without a search (no compatible board left).
"""
import gzip
import json
import os
import random
import sys


def load(run):
    path = f'{run}/rows.jsonl'
    if not os.path.exists(path):
        return {}
    return {r['id']: r for r in map(json.loads, open(path)) if not r.get('error')}


def interval(diffs, rng):
    n = len(diffs)
    means = sorted(sum(diffs[rng.randrange(n)] for _ in range(n)) / n for _ in range(2000))
    return means[50], means[1949]


def main():
    with gzip.open(sys.argv[1], 'rt') as handle:
        cases = {c['id']: c for c in map(json.loads, handle)}
    base_name = sys.argv[2]
    base = load(base_name)
    print(f"baseline {base_name}: {len(base)} positions, unsafe {100 * sum(not r['safe'] for r in base.values()) / max(len(base), 1):.1f}%, "
          f"without a search {sum(r['source'] != 'search' for r in base.values())}")
    rng = random.Random(11)
    for name in sys.argv[3:]:
        rows = load(name)
        ids = sorted(i for i in rows if i in base)
        if not ids:
            print(f'{name}: no rows yet')
            continue
        line = f'{name}: {len(ids)} positions in common'
        for label, part in (('all', ids), ('material within 2', [i for i in ids if abs(cases[i].get('materialBalance', 99)) <= 2])):
            if not part:
                continue
            mine = [float(not rows[i]['safe']) for i in part]
            theirs = [float(not base[i]['safe']) for i in part]
            low, high = interval([a - b for a, b in zip(mine, theirs)], rng)
            line += (f"\n    {label:18s} {len(part):3d}: unsafe {100 * sum(mine) / len(part):4.1f}% against {100 * sum(theirs) / len(part):4.1f}%, "
                     f"difference {100 * (sum(mine) - sum(theirs)) / len(part):+.1f} [{100 * low:+.1f}, {100 * high:+.1f}]")
        line += f"\n    replies without a search: {sum(rows[i]['source'] != 'search' for i in ids)} against {sum(base[i]['source'] != 'search' for i in ids)}"
        print(line)


if __name__ == '__main__':
    main()

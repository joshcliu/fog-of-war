#!/usr/bin/env python3
"""King-attack replay set: unsafe replies by several packages on the cases they all decided.

Each case is a real arena position in which the side to move faced an attack on its king from a piece
it could not see. A reply is unsafe if it leaves the king capturable on the true board.

  python replay_sets.py CASES.jsonl.gz RUN [RUN ...]
"""
import gzip
import json
import random
import sys


def main():
    cases = {}
    with gzip.open(sys.argv[1], 'rt') as handle:
        for line in handle:
            c = json.loads(line)
            cases[c['id']] = c
    runs = {}
    for run in sys.argv[2:]:
        rows = {}
        for line in open(f'{run}/rows.jsonl'):
            r = json.loads(line)
            if not r.get('error'):
                rows[r['id']] = r
        runs[run] = rows
        print(f'{run}: {len(rows)} cases replayed without error')
    common = set.intersection(*(set(r) for r in runs.values()))
    for label in ('fogitos', 'field', 'all'):
        ids = sorted(i for i in common if label == 'all' or cases[i]['set'] == label)
        if not ids:
            continue
        original = sum(cases[i]['recordedLost'] for i in ids)
        print(f'\n{label}: {len(ids)} common cases; the bot that actually played lost its king at once in {100 * original / len(ids):.1f}%')
        rng = random.Random(3)
        for run, rows in runs.items():
            unsafe = [not rows[i]['safe'] for i in ids]
            boot = sorted(sum(rng.choice(unsafe) for _ in unsafe) / len(unsafe) for _ in range(500))
            blind = sum(rows[i]['source'] != 'search' for i in ids)
            print(f'  {run:28s} unsafe replies {100 * sum(unsafe) / len(ids):5.1f}% [{100 * boot[12]:.1f}, {100 * boot[487]:.1f}]   decided without search {blind}')
        names = list(runs)
        for other in names[1:]:
            a, b = runs[names[0]], runs[other]
            better = sum((not b[i]['safe']) and a[i]['safe'] for i in ids)
            worse = sum(b[i]['safe'] and not a[i]['safe'] for i in ids)
            print(f'  {names[0]} safe where {other} was not: {better}; the reverse: {worse}')


if __name__ == '__main__':
    main()

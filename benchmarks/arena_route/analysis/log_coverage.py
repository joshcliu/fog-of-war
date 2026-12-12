#!/usr/bin/env python3
"""How often is the true board among the search boards, from the end-of-search board logs of labelled replays?

  python log_coverage.py LABEL=RUN [LABEL=RUN ...]

Each RUN/rows/*.boards.jsonl holds one "final" line per search with the number of compatible boards and
the index of the true board among the search boards (-1 if absent). Reported by number of compatible
boards, for every run and for the searches present in all of them.
"""
import collections
import glob
import json
import sys

BUCKETS = ((1, 100, 'up to 100'), (101, 10_000, '101 to 10k'), (10_001, 10 ** 9, 'over 10k'), (1, 10 ** 9, 'all'))


def load(run):
    rows = {}
    for path in glob.glob(f'{run}/rows/*.boards.jsonl'):
        case = path.split('/')[-1].split('.')[0]
        for line in open(path):
            try:
                s = json.loads(line)
            except json.JSONDecodeError:
                continue
            if s.get('final'):
                rows[(case, s['generation'])] = (s['belief'], s['truth'] >= 0, len(s['x']))
    return rows


def table(label, rows):
    print(f'{label}: {len(rows)} searches')
    for low, high, name in BUCKETS:
        sub = [r for r in rows.values() if low <= r[0] <= high]
        if sub:
            boards = sorted(r[2] for r in sub)
            print(f'  {name:12s} {len(sub):6d} searches, true board among the search boards {100 * sum(r[1] for r in sub) / len(sub):5.1f}%, search boards median {boards[len(boards) // 2]}')


def main():
    runs = {}
    for item in sys.argv[1:]:
        label, run = item.split('=', 1)
        runs[label] = load(run)
        table(label, runs[label])
    if len(runs) > 1:
        shared = set.intersection(*(set(r) for r in runs.values()))
        print(f'\nsearches present in every run: {len(shared)}')
        for label, rows in runs.items():
            table(label, {k: rows[k] for k in shared})


if __name__ == '__main__':
    main()

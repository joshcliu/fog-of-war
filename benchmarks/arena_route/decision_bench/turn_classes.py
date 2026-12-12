#!/usr/bin/env python3
"""Where the true board stood when a replayed decision went wrong (one replay arm of a bench).

  DEPTH=10 python turn_classes.py CASES.jsonl.gz SET RUN [--against "TEAM,TEAM"]

Every replayed row is put in one class by the search's own record (the harness gives the worker the true board
for measuring only):
  gone            the true board is no longer in the belief
  not searched    in the belief, not among the search's root boards
  searched <1%    among the roots with under 1% of the root prior
  searched 1-5%   1% to 5%
  searched 5%+    5% or more
Per class: rows, mean cost on the true board (bench_read.py's cost: best safe move's value minus the choice's at
depth DEPTH, a king left to be taken costs 1), share giving up 0.3 or more, share leaving the king, and the
share of the set's total cost the class carries. Then the same by the size of the belief.
"""
import collections
import gzip
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from true_regret import engine_values  # noqa: E402


def main():
    args = sys.argv[1:]
    against = None
    if '--against' in args:
        k = args.index('--against'); against = set(args[k + 1].split(',')); del args[k:k + 2]
    path, which, run = args
    cases = {}
    with gzip.open(path, 'rt') as handle:
        for line in handle:
            c = json.loads(line)
            if (which == '*' or c['set'] == which) and (not against or c.get('opponent') in against):
                cases[c['id']] = c
    rows = []
    for line in open(f'{run}/rows.jsonl'):
        r = json.loads(line)
        if r['id'] in cases and not r.get('error') and r.get('source') == 'search' and r.get('choice'):
            rows.append(r)
    fens = {}
    for r in rows:
        c = cases[r['id']]
        fens.setdefault(json.dumps([c['arenaId'], c['ply']]), c['fen'])
    values = engine_values(fens)
    by_class = collections.defaultdict(list)
    by_size = collections.defaultdict(list)
    for r in rows:
        c, m = cases[r['id']], r['metrics']
        v = values[json.dumps([c['arenaId'], c['ply']])]
        if len(v) <= 1:
            continue
        move = r['choice']
        safe = [x for x in v if x in c['safe']] if c.get('safe') else list(v)
        best = max(v[x] for x in safe) if safe else max(v.values())
        lost = bool(c.get('safe')) and move not in c['safe']
        cost = 1. if lost else (max(0., best - v[move]) if move in v else 0.)
        prior = m.get('truthPrior') or 0
        if not m.get('truthInBelief'):
            name = 'gone'
        elif prior <= 0:
            name = 'not searched'
        elif prior < .01:
            name = 'searched <1%'
        elif prior < .05:
            name = 'searched 1-5%'
        else:
            name = 'searched 5%+'
        by_class[name].append((cost, lost))
        n = m.get('positions') or 0
        by_size['up to 128 boards' if n <= 128 else '129 to 1,000' if n <= 1000 else '1,001 to 10,000' if n <= 10000 else 'over 10,000'].append((cost, lost))
    total = sum(x[0] for v in by_class.values() for x in v)
    count = sum(len(v) for v in by_class.values())
    print(f"{run} on set {which}{' against ' + ','.join(sorted(against)) if against else ''}: {count} rows, mean cost {total / max(1, count):.3f}")
    for table, order in ((by_class, ('gone', 'not searched', 'searched <1%', 'searched 1-5%', 'searched 5%+')),
                         (by_size, ('up to 128 boards', '129 to 1,000', '1,001 to 10,000', 'over 10,000'))):
        for name in order:
            v = table.get(name)
            if not v:
                continue
            print(f"   {name:18s} rows {len(v):3d} ({100 * len(v) / count:4.1f}%)   mean cost {sum(x[0] for x in v) / len(v):.3f}   0.3+ {100 * sum(x[0] >= .3 for x in v) / len(v):4.1f}%   "
                  f"king {100 * sum(x[1] for x in v) / len(v):4.1f}%   share of all cost {100 * sum(x[0] for x in v) / max(1e-9, total):4.1f}%")
        print()


if __name__ == '__main__':
    main()

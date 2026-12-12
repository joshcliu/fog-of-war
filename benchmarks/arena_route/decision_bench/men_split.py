#!/usr/bin/env python3
"""Split replay arms on a bench by how many men are left on the true board.

  DEPTH=10 python men_split.py CASES.jsonl.gz SET RUN [RUN ...]

Bands: up to 8 men, 9 to 14, 15 to 22, 23 or more. Per run and band: positions, replays, mean cost
(bench_read.py's cost), share giving up 0.3 or more, share leaving the king, mean expansions, solver passes and
belief size. Only positions every run replayed.
"""
import collections
import gzip
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from true_regret import engine_values  # noqa: E402


def main():
    path, which, specs = sys.argv[1], sys.argv[2], sys.argv[3:]
    cases = {}
    with gzip.open(path, 'rt') as handle:
        for line in handle:
            c = json.loads(line)
            if which == '*' or c['set'] == which:
                cases[c['id']] = c

    def position(i):
        c = cases[i]
        return (c['set'], c['arenaId'], c['ply'])
    runs = []
    for spec in specs:
        rows = {}
        for line in open(f'{spec}/rows.jsonl'):
            r = json.loads(line)
            if r['id'] in cases and not r.get('error') and r.get('source') == 'search' and r.get('choice'):
                rows[r['id']] = r
        runs.append((spec, rows))
    shared = set.intersection(*({position(i) for i in rows} for _, rows in runs))
    fens = {}
    for i, c in cases.items():
        if position(i) in shared:
            fens.setdefault(json.dumps(position(i)), c['fen'])
    values = engine_values(fens)
    names = ['up to 8', '9-14', '15-22', '23+']

    def band(fen):
        n = sum(ch.isalpha() for ch in fen.split()[0])
        return 0 if n <= 8 else 1 if n <= 14 else 2 if n <= 22 else 3
    for spec, rows in runs:
        groups = collections.defaultdict(list)
        for i, r in rows.items():
            c = cases[i]
            if position(i) not in shared:
                continue
            v = values[json.dumps(position(i))]
            if len(v) <= 1:
                continue
            safe = [m for m in v if m in c['safe']] if c.get('safe') else list(v)
            best = max(v[m] for m in safe) if safe else max(v.values())
            lost = bool(c.get('safe')) and r['choice'] not in c['safe']
            cost = 1. if lost else (max(0., best - v[r['choice']]) if r['choice'] in v else 0.)
            groups[band(c['fen'])].append((cost, lost, r['metrics'], position(i)))
        print(spec.split('/')[-1])
        for b in range(4):
            g = groups[b]
            if not g:
                continue
            n = len(g)
            print(f"  men {names[b]:8s} positions {len({x[3] for x in g}):3d} replays {n:4d}   cost {sum(x[0] for x in g) / n:.3f}   0.3+ {100 * sum(x[0] >= .3 for x in g) / n:5.1f}%   "
                  f"king {100 * sum(x[1] for x in g) / n:5.1f}%   expansions {sum(x[2].get('expansions', 0) for x in g) / n:7.0f}   passes {sum(x[2].get('iterations', 0) for x in g) / n:5.0f}   "
                  f"boards {sum(x[2].get('positions', 0) for x in g) / n:7.0f}   seconds {sum(x[2].get('searchSeconds', 0) for x in g) / n:.1f}")


if __name__ == '__main__':
    main()

#!/usr/bin/env python3
"""Split a replay arm on a bench by what the search knew of the true board.

  DEPTH=10 python tl_split.py CASES.jsonl.gz SET RUN [RUN ...] [--list RUN]

Per run, replays are grouped by the root prior share of the true board (metrics.truthPrior): absent from
the belief, under 1%, 1 to 10%, 10 to 90%, over 90%. Per group: replays, mean cost (bench_read.py's cost),
share giving up 0.3 or more, share leaving the king to be taken, mean expansions and solver iterations.
With --list RUN one line per replay of that run with the true board over 90% and a cost of 0.3 or more:
position, move number, choice, best safe move, cost, expansions, the search's own value and strategy.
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
    listed = None
    if '--list' in args:
        k = args.index('--list'); listed = args[k + 1]; del args[k:k + 2]
    path, which, specs = args[0], args[1], args[2:]
    cases = {}
    with gzip.open(path, 'rt') as handle:
        for line in handle:
            c = json.loads(line)
            if which == '*' or c['set'] == which:
                cases[c['id']] = c
    runs = []
    for spec in specs:
        rows = {}
        for line in open(f'{spec}/rows.jsonl'):
            r = json.loads(line)
            if r['id'] in cases and not r.get('error') and r.get('source') == 'search' and r.get('choice'):
                rows[r['id']] = r
        runs.append((spec, rows))
    need = sorted({i for _, rows in runs for i in rows})
    fens = {}
    for i in need:
        c = cases[i]
        fens.setdefault(json.dumps((c['set'], c['arenaId'], c['ply'])), c['fen'])
    values = engine_values(fens)
    bands = ['absent', 'under 1%', '1-10%', '10-90%', 'over 90%']

    def band(m):
        if not m.get('truthInBelief'):
            return 0
        s = m.get('truthPrior') or 0.
        return 1 if s < .01 else 2 if s < .1 else 3 if s < .9 else 4
    for spec, rows in runs:
        groups = collections.defaultdict(list)
        for i, r in rows.items():
            c = cases[i]
            v = values[json.dumps((c['set'], c['arenaId'], c['ply']))]
            if len(v) <= 1:
                continue
            safe = [m for m in v if m in c['safe']] if c.get('safe') else list(v)
            best = max(safe, key=lambda m: v[m]) if safe else max(v, key=lambda m: v[m])
            lost = bool(c.get('safe')) and r['choice'] not in c['safe']
            cost = 1. if lost else (max(0., v[best] - v[r['choice']]) if r['choice'] in v else 0.)
            groups[band(r['metrics'])].append((cost, lost, r, c, best, v))
        print(spec.split('/')[-1])
        for b in range(5):
            g = groups[b]
            if not g:
                continue
            n = len(g)
            print(f"  true board {bands[b]:9s} replays {n:4d}   cost {sum(x[0] for x in g) / n:.3f}   0.3+ {100 * sum(x[0] >= .3 for x in g) / n:5.1f}%   "
                  f"king {100 * sum(x[1] for x in g) / n:5.1f}%   expansions {sum(x[2]['metrics'].get('expansions', 0) for x in g) / n:7.0f}   "
                  f"iterations {sum(x[2]['metrics'].get('iterations', 0) for x in g) / n:5.0f}   boards {sum(x[2]['metrics'].get('positions', 0) for x in g) / n:7.0f}")
        if listed and spec.split('/')[-1] == listed.split('/')[-1]:
            for cost, lost, r, c, best, v in sorted(groups[4], key=lambda x: -x[0]):
                if cost < .3:
                    continue
                m = r['metrics']
                top = sorted((m.get('strategy') or {}).items(), key=lambda kv: -kv[1])[:3]
                print(f"    {c['arenaId']}-{c['ply']:<4d} {c.get('opponent', '')[:14]:14s} move {c['ply'] // 2 + 1:3d}  chose {r['choice']} ({v.get(r['choice'], 0):+.2f})  best {best} ({v[best]:+.2f})  "
                      f"cost {cost:.2f}{' KING' if lost else ''}  exp {m.get('expansions')}  it {m.get('iterations')}  strat {' '.join(f'{a} {p:.2f}' for a, p in top)}")
                print(f"        fen {c['fen']}")


if __name__ == '__main__':
    main()

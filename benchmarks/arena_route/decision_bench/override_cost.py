#!/usr/bin/env python3
"""What the post-search king check does to the search's move on a bench.

  DEPTH=10 python override_cost.py CASES.jsonl.gz RUN [RUN ...]

For every replay where the king check replaced the searched move (metrics.kingOverride), the cost of the move
played and of the move the search had chosen (metrics.kingSearchedMove), on the true board (bench_read.py's
cost: best safe move's value minus the move's at depth DEPTH, a king left to be taken costs 1). Per run and set:
replays, overrides, and over the overrides the mean cost and the king-left share of the played and of the
searched move.
"""
import collections
import gzip
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from true_regret import engine_values  # noqa: E402


def main():
    path, specs = sys.argv[1], sys.argv[2:]
    cases = {}
    with gzip.open(path, 'rt') as handle:
        for line in handle:
            c = json.loads(line)
            cases[c['id']] = c
    for spec in specs:
        rows = []
        for line in open(f'{spec}/rows.jsonl'):
            r = json.loads(line)
            if r['id'] in cases and not r.get('error') and r.get('source') == 'search' and r.get('choice'):
                rows.append(r)
        hit = [r for r in rows if r['metrics'].get('kingOverride') and r['metrics'].get('kingSearchedMove')]
        fens = {r['id']: cases[r['id']]['fen'] for r in hit}
        values = engine_values(fens) if fens else {}
        out = collections.defaultdict(list)
        total = collections.Counter(cases[r['id']]['set'] for r in rows)
        for r in hit:
            c, v = cases[r['id']], values[r['id']]
            if len(v) <= 1:
                continue
            safe = [m for m in v if m in c['safe']] if c.get('safe') else list(v)
            best = max(v[m] for m in safe) if safe else max(v.values())

            def cost(move):
                lost = bool(c.get('safe')) and move not in c['safe']
                return (1. if lost else (max(0., best - v[move]) if move in v else 0.)), lost
            out[c['set']].append((cost(r['choice']), cost(r['metrics']['kingSearchedMove']), r))
        print(spec.split('/')[-1])
        for name in sorted(total):
            g = out[name]
            n = len(g)
            if not n:
                print(f"  {name:8s} replays {total[name]:4d}   overrides 0")
                continue
            print(f"  {name:8s} replays {total[name]:4d}   overrides {n:3d} ({100 * n / total[name]:.1f}%)   played: cost {sum(x[0][0] for x in g) / n:.3f} king {sum(x[0][1] for x in g)}   "
                  f"searched: cost {sum(x[1][0] for x in g) / n:.3f} king {sum(x[1][1] for x in g)}   better {sum(x[0][0] < x[1][0] - 1e-9 for x in g)} worse {sum(x[0][0] > x[1][0] + 1e-9 for x in g)}")


if __name__ == '__main__':
    main()

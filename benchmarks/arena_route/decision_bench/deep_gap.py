#!/usr/bin/env python3
"""The deep check's rows read at other thresholds, without replaying.

  DEPTH=10 python deep_gap.py CASES.jsonl.gz RUN [--against "TEAM,TEAM"] [--list]

RUN is a replay folder whose arm had the deep check decide alone (FOW_DEEP_BLEND=1, FOW_DEEP_BROAD=-1, a small
FOW_DEEP_GAP). Each row then holds the search's own move (deepSearchedMove, or the choice where nothing was
replaced), the move the deep values like best (the choice where it was replaced), and both deep values
(deepChosen, deepBest). For a threshold t the bot would have played the replacement where deepBest - deepChosen
is t or more, and the search's move otherwise, so one replay gives the whole curve. Costs are bench_read.py's
(best safe move's value minus the move's on the true board, king left = 1; a position's cost is the mean over
its copies). Per set and threshold: replays replaced, mean cost over positions, share of replays at 0.3 or more,
king left; the first line (search) is the search's own move everywhere, the last (always) every replacement.
With --list one line per replaced row: gap, both moves and their costs.
"""
import collections
import gzip
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from true_regret import engine_values  # noqa: E402

GAPS = [.03, .05, .08, .1, .15, .2, .3, .5]


def main():
    args = sys.argv[1:]
    against = None
    listing = '--list' in args
    if listing:
        args.remove('--list')
    if '--against' in args:
        k = args.index('--against'); against = set(args[k + 1].split(',')); del args[k:k + 2]
    path, run = args
    cases = {}
    with gzip.open(path, 'rt') as handle:
        for line in handle:
            c = json.loads(line)
            if against and c.get('opponent') not in against:
                continue
            cases[c['id']] = c
    rows = []
    for line in open(f'{run}/rows.jsonl'):
        r = json.loads(line)
        if r['id'] in cases and not r.get('error') and r.get('choice') and r.get('source') == 'search':
            rows.append(r)
    fens = {}
    for r in rows:
        c = cases[r['id']]
        fens.setdefault(json.dumps([c['set'], c['arenaId'], c['ply']]), c['fen'])
    values = engine_values(fens)

    def cost(c, move):
        v = values[json.dumps([c['set'], c['arenaId'], c['ply']])]
        safe = [m for m in v if m in c['safe']] if c.get('safe') else list(v)
        best = max(v[m] for m in safe) if safe else max(v.values())
        lost = bool(c.get('safe')) and move not in c['safe']
        return (1. if lost else (max(0., best - v[move]) if move in v else 0.)), lost

    for which in sorted({c['set'] for c in cases.values()}):
        mine = [r for r in rows if cases[r['id']]['set'] == which]
        if not mine:
            continue
        ran = sum(1 for r in mine if 'deepJobs' in r['metrics'])
        print(f"{run} on set {which}{' against ' + ','.join(sorted(against)) if against else ''}: {len(mine)} replays, deep check ran on {ran}")
        table = []
        for r in mine:
            c, m = cases[r['id']], r['metrics']
            replaced = bool(m.get('deepOverride'))
            searched = m.get('deepSearchedMove') if replaced else r['choice']
            gap = (m.get('deepBest', 0.) - m.get('deepChosen', 0.)) if replaced else 0.
            table.append((r, c, searched, r['choice'], gap, replaced))
        for name, t in [('search', 9.)] + [(f'gap {g:.2f}', g) for g in GAPS] + [('always', 0.)]:
            per = collections.defaultdict(list)
            n = big = king = 0
            for r, c, searched, final, gap, replaced in table:
                use = replaced and gap >= t
                x, lost = cost(c, final if use else searched)
                per[(c['arenaId'], c['ply'])].append(x)
                n += use; big += x >= .3; king += lost
            mean = sum(sum(v) / len(v) for v in per.values()) / len(per)
            print(f"  {name:9s} replaced {n:3d}   cost {mean:.3f}   0.3+ {100 * big / len(table):4.1f}%   king {100 * king / len(table):4.1f}%")
        if listing:
            for r, c, searched, final, gap, replaced in sorted(table, key=lambda x: -x[4]):
                if replaced:
                    a, _ = cost(c, searched); b, _ = cost(c, final)
                    print(f"    {r['id']:28s} boards {r['metrics'].get('positions')} gap {gap:.2f}  {searched} {a:.2f} -> {final} {b:.2f}  {'better' if b < a - .02 else 'worse' if b > a + .02 else 'same'}")


if __name__ == '__main__':
    main()

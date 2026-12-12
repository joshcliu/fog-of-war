#!/usr/bin/env python3
"""Read replay arms on a bench of arena positions, position by position, against a base arm.

  DEPTH=10 python bench_read.py CASES.jsonl.gz SET BASE_RUN [ARM_RUN ...] [--against "TEAM,TEAM"] [--from-move N] [--list]

SET is one set of the cases file (turn, control) or * for all. A run is a replay folder (rows.jsonl); the
word GAME stands for the move the game itself played at each position (the case's recordedMove), so that a
bot's choices can be read beside the moves of the team whose positions these are.

Every legal move is valued on the true board by the release engine at depth DEPTH (true_regret.py's values:
tanh(centipawns / 600), a pawn about 0.165). A choice's cost is the best safe move's value minus its own; a
move that leaves the king to be taken costs 1. A position's cost is the mean over its copies. Only positions
that every run has replayed (at least one copy each) are read. Per run:
  cost          mean over positions, with a bootstrap interval over positions
  0.165+, 0.3+  share of replays giving up over a pawn, and 0.3 or more
  king          share of replays leaving the king to be taken
  same          share of replays choosing the game's own move
  vs base       difference in mean cost to the first run on the same positions, with its interval
With --against only positions from games against the listed teams; with --from-move N only own move N or later.
With --list one line per position: the game's move and each run's choices with their costs.
"""
import collections
import gzip
import json
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from true_regret import engine_values  # noqa: E402


def main():
    args = sys.argv[1:]
    against = None
    first_move = 0
    listing = '--list' in args
    if listing:
        args.remove('--list')
    if '--against' in args:
        k = args.index('--against'); against = set(args[k + 1].split(',')); del args[k:k + 2]
    if '--from-move' in args:
        k = args.index('--from-move'); first_move = int(args[k + 1]); del args[k:k + 2]
    path, which, specs = args[0], args[1], args[2:]
    cases = {}
    with gzip.open(path, 'rt') as handle:
        for line in handle:
            c = json.loads(line)
            if which != '*' and c['set'] != which:
                continue
            if against and c.get('opponent') not in against:
                continue
            if c['ply'] // 2 + 1 < first_move:
                continue
            cases[c['id']] = c

    def position(i):
        c = cases[i]
        return (c['set'], c['arenaId'], c['ply'])
    runs = []
    for spec in specs:
        rows = {}
        if spec == 'GAME':
            rows = {i: c['recordedMove'] for i, c in cases.items()}
        else:
            for line in open(f'{spec}/rows.jsonl'):
                r = json.loads(line)
                if r['id'] not in cases or r.get('error') or (r.get('source') != 'search' and not os.environ.get('ANY_SOURCE')):
                    continue
                if r.get('choice'):
                    rows[r['id']] = r['choice']
        runs.append((spec, rows))
    shared = set.intersection(*({position(i) for i in rows} for _, rows in runs)) if runs else set()
    need = sorted(i for i in cases if position(i) in shared)
    fens = {}
    for i in need:
        fens.setdefault(position(i), cases[i]['fen'])
    values = engine_values({json.dumps(k): f for k, f in fens.items()})
    values = {tuple(json.loads(k)): v for k, v in values.items()}
    usable = sorted(p for p in shared if len(values.get(p, {})) > 1)
    print(f"{path} set {which}{' against ' + ','.join(sorted(against)) if against else ''}{f' from own move {first_move}' if first_move else ''}: "
          f"{len(usable)} positions replayed by every run")
    if not usable:
        return
    rng = random.Random(9)
    picks = [[rng.randrange(len(usable)) for _ in usable] for _ in range(1000)]
    table = {}
    for spec, rows in runs:
        per = collections.defaultdict(list)
        for i, move in rows.items():
            p = position(i)
            if p not in values or len(values[p]) <= 1:
                continue
            c, v = cases[i], values[p]
            safe = [m for m in v if m in c['safe']] if c.get('safe') else list(v)
            best = max(v[m] for m in safe) if safe else max(v.values())
            lost = bool(c.get('safe')) and move not in c['safe']
            cost = 1. if lost else (max(0., best - v[move]) if move in v else 0.)
            per[p].append((move, cost, lost, move == c['recordedMove']))
        table[spec] = per
    base = table[runs[0][0]]

    def mean(per, p):
        return sum(x[1] for x in per[p]) / len(per[p])
    for spec, _ in runs:
        per = table[spec]
        costs = [mean(per, p) for p in usable]
        replays = [x for p in usable for x in per[p]]
        boot = sorted(sum(costs[k] for k in pick) / len(pick) for pick in picks)
        diff = [mean(per, p) - mean(base, p) for p in usable]
        dboot = sorted(sum(diff[k] for k in pick) / len(pick) for pick in picks)
        n = len(replays)
        print(f"  {spec.split('/')[-1]:10s} cost {sum(costs) / len(costs):.3f} [{boot[25]:.3f}, {boot[974]:.3f}]   0.165+ {100 * sum(x[1] > .165 for x in replays) / n:4.1f}%   "
              f"0.3+ {100 * sum(x[1] >= .3 for x in replays) / n:4.1f}%   king {100 * sum(x[2] for x in replays) / n:4.1f}%   same {100 * sum(x[3] for x in replays) / n:4.1f}%   "
              f"replays {n}   vs base {sum(diff) / len(diff):+.3f} [{dboot[25]:+.3f}, {dboot[974]:+.3f}]")
    if listing:
        for p in usable:
            c = next(cases[i] for i in need if position(i) == p)
            text = '  '.join(f"{spec.split('/')[-1]}: " + ' '.join(f'{m} {cost:.2f}' for m, cost, _, _ in table[spec][p]) for spec, _ in runs)
            print(f"  {p[1]}-{p[2]:<4d} {c.get('opponent', '')[:14]:14s} game {c['recordedMove']}   {text}")


if __name__ == '__main__':
    main()

#!/usr/bin/env python3
"""Decision rules over the deep check's table, read against the true board without replaying.

  DEPTH=10 python deep_rules.py CASES.jsonl.gz RUN [--against "TEAM,TEAM"] [--max-boards N] [--first K]
                                [--boards N] [--list RULE]

RUN is a replay folder of an arm with FOW_DEEP_DUMP=1 (worker fast79): each row holds the candidates (deepMoves:
the search's own move first, then the search's next best, then the scan's), the search's value of each
(deepSearch) and, per board of the belief, its weight and every candidate's value at the deep check's depth
(deepTable). A rule picks a candidate from that; its cost is bench_read.py's (the best safe move's value on the
true board minus the move's, king left = 1, a position's cost the mean over its copies).

Rules (g a threshold on the gain over the search's move, x the even share mixed into the weights):
  search            the search's own move
  mean g            the best mean over the belief, if it beats the search's move by g
  flat x g          the same with weights (1 - x) * weight + x / boards
  veto t d g        mean g, but never into a move that is worse than the search's move by d or more on boards
                    holding t or more of the weight (the next best is tried)
  guard t d g       the search's move stands unless it is worse than the replacement by d or more on boards
                    holding t or more of the weight (a blunder check: only repairs, never improves), and the
                    replacement is the best mean that is not itself so exposed against the search's move
  heavy x g         flat x g on the heaviest boards alone, the boards drawn evenly from the rest of a large
                    belief (worker fast81, written with a negative weight) left out
  quad g            least mean squared shortfall against the best candidate on each board, if its mean is
                    not below the search's move by more than g (g is a tolerance here)
  worst q g         best mean over the worst q of the weight (lower tail), if it beats the search's move by g
  blend q l g       (1 - l) * the mean with a quarter even + l * the mean over the worst q of the weight
  oracle            the candidate that is best on the true board: what no rule over these candidates can beat
With --first K only the first K candidates are open (6: what arm DC8 searched); with --boards N only the N
heaviest boards of the table count (a shorter time limit); --thin H D keeps the H heaviest boards and D of the
drawn ones, which then stand for all the rest (a smaller deep check on a large belief, worker fast81's
table); --max-boards N reads only rows whose belief has at
most N boards. --list RULE prints, for a rule named as in the output, every row where it leaves the search's
move: both moves, their costs, the belief's size.
"""
import collections
import gzip
import json
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from true_regret import engine_values  # noqa: E402


def parse(m):
    moves = m['deepMoves'].split()
    search = [float(x) for x in m['deepSearch'].split()]
    table = []
    for entry in m['deepTable'].split(';'):
        if not entry:
            continue
        p = [float(x) for x in entry.split(',')]
        if len(p) == len(moves) + 1:
            table.append((abs(p[0]), p[1:], p[0] < 0))   # a negative weight marks a board drawn evenly (fast81)
    return moves, search, table


def means(table, k, x=0.):
    total = sum(w for w, _, _ in table)
    n = len(table)
    out = [0.] * k
    for w, v, _ in table:
        ww = (1 - x) * w / total + x / n
        for a in range(k):
            out[a] += ww * v[a]
    return out


def exposed(table, a, b, d):
    """Weight share of the boards on which candidate a is worse than candidate b by d or more."""
    total = sum(w for w, _, _ in table)
    return sum(w for w, v, _ in table if v[a] <= v[b] - d) / total


def rule_mean(table, k, g, x=0.):
    mu = means(table, k, x)
    best = max(range(k), key=lambda a: mu[a])
    return best if mu[best] >= mu[0] + g else 0


def rule_heavy(table, k, g, x=0.):
    """The mean rule on the heaviest boards alone (the drawn ones left out)."""
    own = [row for row in table if not row[2]]
    return rule_mean(own, k, g, x) if own else 0


def rule_veto(table, k, t, d, g):
    mu = means(table, k)
    for a in sorted(range(1, k), key=lambda a: -mu[a]):
        if mu[a] < mu[0] + g:
            break
        if exposed(table, a, 0, d) < t:
            return a
    return 0


def rule_guard(table, k, t, d, g):
    mu = means(table, k)
    for a in sorted(range(1, k), key=lambda a: -mu[a]):
        if mu[a] < mu[0] + g:
            break
        if exposed(table, 0, a, d) >= t and exposed(table, a, 0, d) < t:
            return a
    return 0


def rule_quad(table, k, g):
    total = sum(w for w, _, _ in table)
    mu = means(table, k)
    loss = [0.] * k
    for w, v, _ in table:
        top = max(v[:k])
        for a in range(k):
            loss[a] += w / total * (top - v[a]) ** 2
    best = min(range(k), key=lambda a: loss[a])
    return best if best and loss[best] < loss[0] and mu[best] >= mu[0] - g else 0


def tail_mean(table, a, q):
    """Candidate a's mean over the worst q of the weight (its own worst boards)."""
    total = sum(w for w, _, _ in table)
    rows = sorted(((v[a], w / total) for w, v, _ in table))
    left, acc = q, 0.
    for value, w in rows:
        take = min(w, left)
        acc += take * value
        left -= take
        if left <= 0:
            break
    return acc / (q - left) if q - left > 0 else 0.


def rule_worst(table, k, q, g):
    score = [tail_mean(table, a, q) for a in range(k)]
    best = max(range(k), key=lambda a: score[a])
    return best if score[best] >= score[0] + g else 0


def rule_blend(table, k, q, lam, g, x=.25):
    """(1 - lam) * the mean with the even share x + lam * the mean over the worst q of the weight."""
    mu = means(table, k, x)
    score = [(1 - lam) * mu[a] + lam * tail_mean(table, a, q) for a in range(k)]
    best = max(range(k), key=lambda a: score[a])
    return best if score[best] >= score[0] + g else 0


RULES = [('search', lambda t, k: 0), ('oracle', None)]
for g in (.03, .08, .15, .25, .4):
    RULES.append((f'mean {g}', lambda t, k, g=g: rule_mean(t, k, g)))
for x in (.1, .15, .25, .35, .5, .75, 1.):
    for g in (.02, .03, .05, .08, .15):
        RULES.append((f'flat {x} {g}', lambda t, k, x=x, g=g: rule_mean(t, k, g, x)))
for x in (0., .25, .5):
    RULES.append((f'heavy {x} 0.03', lambda t, k, x=x: rule_heavy(t, k, .03, x)))
for t in (.005, .02, .05):
    for d in (.3, .6):
        for g in (.03, .15):
            RULES.append((f'veto {t} {d} {g}', lambda tb, k, t=t, d=d, g=g: rule_veto(tb, k, t, d, g)))
for t in (.02, .05, .1, .2):
    for d in (.3, .6):
        for g in (.0, .08):
            RULES.append((f'guard {t} {d} {g}', lambda tb, k, t=t, d=d, g=g: rule_guard(tb, k, t, d, g)))
for g in (.0, .05, .15):
    RULES.append((f'quad {g}', lambda t, k, g=g: rule_quad(t, k, g)))
for q in (.05, .1, .25, .5):
    for g in (.03, .05, .08, .15):
        RULES.append((f'worst {q} {g}', lambda t, k, q=q, g=g: rule_worst(t, k, q, g)))
for q in (.1, .25):
    for lam in (.25, .5, .75):
        for g in (.03, .05):
            RULES.append((f'blend {q} {lam} {g}', lambda t, k, q=q, lam=lam, g=g: rule_blend(t, k, q, lam, g)))


def main():
    args = sys.argv[1:]
    against = None
    first = boards = cap = 0
    listed = None
    thin = None
    if '--thin' in args:
        k = args.index('--thin'); thin = (int(args[k + 1]), int(args[k + 2])); del args[k:k + 3]
    for name in ('--against', '--first', '--boards', '--max-boards', '--list'):
        if name in args:
            k = args.index(name); value = args[k + 1]; del args[k:k + 2]
            if name == '--against':
                against = set(value.split(','))
            elif name == '--first':
                first = int(value)
            elif name == '--boards':
                boards = int(value)
            elif name == '--max-boards':
                cap = int(value)
            else:
                listed = value
    path, run = args
    cases = {}
    with gzip.open(path, 'rt') as handle:
        for line in handle:
            c = json.loads(line)
            if against and c.get('opponent') not in against:
                continue
            cases[c['id']] = c
    rows = []
    skipped = 0
    for line in open(f'{run}/rows.jsonl'):
        r = json.loads(line)
        if r['id'] not in cases or r.get('error') or not r.get('choice') or r.get('source') != 'search':
            continue
        m = r['metrics']
        if cap and (m.get('positions') or 0) > cap:
            continue
        if 'deepTable' not in m:
            skipped += 1
            rows.append((r, None))
            continue
        moves, search, table = parse(m)
        if boards:
            table = table[:boards]
        if thin:
            own = [row for row in table if not row[2]]
            drawn = [row for row in table if row[2]]
            rest = sum(w for w, _, _ in drawn) + sum(w for w, _, _ in own[thin[0]:])
            keep = drawn[:thin[1]]
            table = own[:thin[0]] + [(rest / len(keep), v, True) for _, v, _ in keep] if keep else own[:thin[0]]
        rows.append((r, (moves, search, table) if table else None))
    fens = {}
    for r, _ in rows:
        c = cases[r['id']]
        fens.setdefault(json.dumps([c['set'], c['arenaId'], c['ply']]), c['fen'])
    values = engine_values(fens)
    # as bench_read.py: a position with at most one valued move is not read
    rows = [(r, d) for r, d in rows
            if len(values.get(json.dumps([cases[r['id']]['set'], cases[r['id']]['arenaId'], cases[r['id']]['ply']]), {})) > 1]

    def cost(c, move):
        v = values[json.dumps([c['set'], c['arenaId'], c['ply']])]
        safe = [m for m in v if m in c['safe']] if c.get('safe') else list(v)
        best = max(v[m] for m in safe) if safe else max(v.values())
        lost = bool(c.get('safe')) and move not in c['safe']
        return (1. if lost else (max(0., best - v[move]) if move in v else 0.)), lost

    rng = random.Random(9)
    for which in sorted({c['set'] for c in cases.values()}):
        mine = [(r, d) for r, d in rows if cases[r['id']]['set'] == which]
        if not mine:
            continue
        with_table = sum(1 for _, d in mine if d)
        covered = [r['metrics'].get('deepMass', 0.) / max(1e-12, r['metrics'].get('deepWhole', 1.)) for r, d in mine if d]
        print(f"{run} on set {which}{' against ' + ','.join(sorted(against)) if against else ''}: {len(mine)} replays, {with_table} with a table"
              f"{f', median share of the belief in it {sorted(covered)[len(covered) // 2]:.2f}' if covered else ''}"
              f"{f', first {first} candidates' if first else ''}{f', {boards} heaviest boards' if boards else ''}"
              f"{f', {thin[0]} heaviest and {thin[1]} drawn boards' if thin else ''}")
        keys = sorted({(cases[r['id']]['arenaId'], cases[r['id']]['ply']) for r, _ in mine})
        picks = [[rng.randrange(len(keys)) for _ in keys] for _ in range(1000)]
        base = None
        for name, rule in RULES:
            per = collections.defaultdict(list)
            n = big = king = 0
            notes = []
            for r, d in mine:
                c = cases[r['id']]
                m = r['metrics']
                own = m.get('deepSearchedMove') if m.get('deepOverride') else r['choice']
                move = own
                if d:
                    moves, search, table = d
                    k = min(len(moves), first) if first else len(moves)
                    a = rule(table, k) if rule else min(range(k), key=lambda j: cost(c, moves[j])[0])
                    move = moves[a]
                    own = moves[0]
                x, lost = cost(c, move)
                per[(c['arenaId'], c['ply'])].append(x)
                n += move != own; big += x >= .3; king += lost
                if listed == name and move != own:
                    y, _ = cost(c, own)
                    notes.append(f"      {r['id']:28s} boards {m.get('positions')}  {own} {y:.2f} -> {move} {x:.2f}  {'better' if x < y - .02 else 'worse' if x > y + .02 else 'same'}")
            vec = [sum(per[k]) / len(per[k]) for k in keys]
            if base is None:
                base = vec
            diff = [a - b for a, b in zip(vec, base)]
            boot = sorted(sum(diff[i] for i in pick) / len(pick) for pick in picks)
            print(f"  {name:20s} left the search's move {n:3d}   cost {sum(vec) / len(vec):.3f}   0.3+ {100 * big / len(mine):4.1f}%   king {100 * king / len(mine):4.1f}%"
                  f"   vs search {sum(diff) / len(diff):+.3f} [{boot[25]:+.3f}, {boot[974]:+.3f}]")
            for note in notes:
                print(note)


if __name__ == '__main__':
    main()

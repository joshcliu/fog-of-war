#!/usr/bin/env python3
"""How much does each run's chosen move give up on the true board?

For every replayed decision the release engine values each legal move on the true board (one
quiescence search per move, as the bot's own leaf values). A choice's regret is the best value
minus its own, in the search's units (a pawn is about 0.165); a move that leaves the king
capturable is counted separately. The bot never sees the true board; this is a yardstick only.

  true_regret.py CASES.jsonl.gz RUN[:FIELD] [RUN[:FIELD] ...]     FIELD: choice (default), lastMove, meanMove, heldMove

Moves played without a search (no compatible board left: the standby move) are left out unless ANY_SOURCE=1.
Set DEPTH=n in the environment to value the moves with a depth-n engine search on the true board
instead of the one-pass quiescence values (which cannot credit anything a deeper search finds).
"""
import gzip
import json
import math
import os
import random
import subprocess
import sys

sys.path.insert(0, 'src')
ENGINE = 'sf-fast-sse2/src/stockfish'


def engine_values(fens):
    p = subprocess.Popen([ENGINE], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1 << 20)

    def cmd(text):
        p.stdin.write(text + '\n')
    for text in ('uci', 'setoption name Threads value 1', 'setoption name Hash value 16', 'setoption name MultiPV value 256', 'ucinewgame', 'isready'):
        cmd(text)
    p.stdin.flush()
    while p.stdout.readline().strip() != 'readyok':
        pass
    out = {}
    for key, fen in fens.items():
        cmd('position fen ' + fen)
        cmd(f"go depth {os.environ['DEPTH']}" if os.environ.get('DEPTH') else 'evalmoves')
        p.stdin.flush()
        scores = {}
        while True:
            line = p.stdout.readline()
            if not line or line.startswith('bestmove'):
                break
            if line.startswith('info ') and ' pv ' in line and ' score ' in line:
                t = line.split()
                kind, v = t[t.index('score') + 1], int(t[t.index('score') + 2])
                if 'depth' in t and os.environ.get('DEPTH') and t[t.index('depth') + 1] != os.environ['DEPTH']:
                    continue        # keep only the final depth's lines
                scores[t[t.index('pv') + 1]] = math.tanh((v if kind == 'cp' else (100000 if v > 0 else -100000)) / 600)
        out[key] = scores
    cmd('quit')
    p.stdin.flush()
    return out


def main():
    cases = {}
    with gzip.open(sys.argv[1], 'rt') as handle:
        for line in handle:
            c = json.loads(line)
            cases[c['id']] = c
    runs = []
    for spec in sys.argv[2:]:
        run, _, field = spec.partition(':')
        rows = {}
        for line in open(f'{run}/rows.jsonl'):
            r = json.loads(line)
            if r.get('error') or (r.get('source') != 'search' and not os.environ.get('ANY_SOURCE')):
                continue
            move = r['choice'] if not field or field == 'choice' else (r.get('metrics') or {}).get(field)
            if move:
                rows[r['id']] = move
        runs.append((spec, rows))
    common = sorted(set.intersection(*(set(rows) for _, rows in runs)))
    values = engine_values({i: cases[i]['fen'] for i in common})
    usable = [i for i in common if len(values[i]) > 1]
    print(f'{len(usable)} decisions replayed by every run')
    table = {}
    for spec, rows in runs:
        regret, lost = [], []
        for i in usable:
            move, v = rows[i], values[i]
            unsafe = move not in cases[i]['safe']
            lost.append(unsafe)
            best = max(v[m] for m in v if m in cases[i]['safe']) if any(m in cases[i]['safe'] for m in v) else max(v.values())
            regret.append(None if unsafe or move not in v else max(0., best - v[move]))
        table[spec] = (regret, lost)
    rng = random.Random(9)
    picks = [[rng.randrange(len(usable)) for _ in usable] for _ in range(400)]
    base_regret, base_lost = table[runs[0][0]]

    def cost(regret, lost, k):          # a lost king counts as giving up everything (1.0)
        return 1. if lost[k] else (regret[k] if regret[k] is not None else 0.)
    for spec, _ in runs:
        regret, lost = table[spec]
        ok = [x for x in regret if x is not None]
        costs = [cost(regret, lost, k) for k in range(len(usable))]
        boot = sorted(sum(costs[k] for k in pick) / len(pick) for pick in picks)
        diff = [cost(regret, lost, k) - cost(base_regret, base_lost, k) for k in range(len(usable))]
        dboot = sorted(sum(diff[k] for k in pick) / len(pick) for pick in picks)
        print(f'  {spec:34s} king left capturable {100 * sum(lost) / len(lost):4.1f}%   mean value given up otherwise {sum(ok) / max(len(ok), 1):.4f}   '
              f'gave up over a pawn (0.165) {100 * sum(x > .165 for x in ok) / max(len(ok), 1):4.1f}%   combined cost {sum(costs) / len(costs):.4f} [{boot[10]:.4f}, {boot[389]:.4f}]   '
              f'vs first run {sum(diff) / len(diff):+.4f} [{dboot[10]:+.4f}, {dboot[389]:+.4f}]')


if __name__ == '__main__':
    main()

#!/usr/bin/env python3
"""How predictable are a bot's moves from the true board with the engine's one-pass move values?

For each position (true board, move played) the release engine values every legal move with one
quiescence search (evalmoves). Reports how often the played move is the engine's first choice or in
its top three, and how much likelier it is under a softmax of those values than under an even
spread over the legal moves.

  python move_predictability.py POSITIONS.jsonl [ENGINE]
"""
import collections
import json
import math
import subprocess
import sys

sys.path.insert(0, 'src')
from referee import FowBoard, fow_moves  # noqa: E402

TEMPERATURES = (0.05, 0.1, 0.2, 0.4)


def main():
    rows = [json.loads(line) for line in open(sys.argv[1])]
    engine = sys.argv[2] if len(sys.argv) > 2 else 'sf-fast-sse2/src/stockfish'
    p = subprocess.Popen([engine], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1 << 20)

    def cmd(text):
        p.stdin.write(text + '\n')
    for text in ('uci', 'setoption name Threads value 1', 'setoption name Hash value 16', 'setoption name MultiPV value 256', 'ucinewgame', 'isready'):
        cmd(text)
    p.stdin.flush()
    while p.stdout.readline().strip() != 'readyok':
        pass
    stats = collections.defaultdict(lambda: collections.defaultdict(float))
    for row in rows:
        board = FowBoard(row['fen'])
        king = board.king(not board.turn)
        if king is None or board.is_attacked_by(board.turn, king):
            continue        # the mover can take the king: the engine cannot value this position
        cmd('position fen ' + row['fen'])
        cmd('evalmoves')
        p.stdin.flush()
        scores = {}
        while True:
            line = p.stdout.readline()
            if not line or line.startswith('bestmove'):
                break
            if line.startswith('info ') and ' pv ' in line and ' score ' in line:
                t = line.split()
                kind, v = t[t.index('score') + 1], int(t[t.index('score') + 2])
                scores[t[t.index('pv') + 1]] = v if kind == 'cp' else (100000 if v > 0 else -100000)
        if row['move'] not in scores or len(scores) < 2:
            continue
        values = {m: math.tanh(v / 600) for m, v in scores.items()}
        ranked = sorted(values, key=values.get, reverse=True)
        rank = ranked.index(row['move'])
        best = values[ranked[0]]
        for key in ('all', row['bot'] if row['bot'] in ('Greek Gift', 'Strongly Invisible', 'Fogitos', 'Knight Vision', 'Decent Chess Bot') else 'other bots'):
            s = stats[key]
            s['n'] += 1
            s['top1'] += rank == 0
            s['top3'] += rank < 3
            s['tie'] += values[row['move']] >= best - 1e-9
            s['legal'] += len(values)
            s['uniform'] += math.log(len(values))
            s['regret'] += best - values[row['move']]
            for temp in TEMPERATURES:
                z = sum(math.exp((v - best) / temp) for v in values.values())
                # mix with an even spread so no move is impossible
                prob = .9 * math.exp((values[row['move']] - best) / temp) / z + .1 / len(values)
                s[f'nll{temp}'] -= math.log(prob)
    cmd('quit')
    p.stdin.flush()
    print(f"{'mover':20s}{'n':>6s}{'legal':>7s}{'first choice':>14s}{'top three':>11s}{'value given up':>16s}{'even spread':>13s}" + ''.join(f'{"T=" + str(t):>9s}' for t in TEMPERATURES) + '   (last columns: mean surprise in nats; lower is more predictable)')
    for key, s in sorted(stats.items(), key=lambda kv: -kv[1]['n']):
        n = s['n']
        print(f"{key:20s}{int(n):6d}{s['legal'] / n:7.1f}{100 * s['top1'] / n:13.1f}%{100 * s['top3'] / n:10.1f}%{s['regret'] / n:16.3f}{s['uniform'] / n:13.2f}" + ''.join(f"{s[f'nll{t}'] / n:9.2f}" for t in TEMPERATURES))


if __name__ == '__main__':
    main()

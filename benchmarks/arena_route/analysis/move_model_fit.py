#!/usr/bin/env python3
"""Fit a model of which unseen move an arena bot plays, among the moves the defender could not tell apart.

Each record is a true arena position, the move played, and the defender's view before and after it.
Only positions where the played move left the defender's view unchanged are used; the candidates are
all legal moves that would also have left it unchanged (exactly the moves a belief update must weigh).
Features of a candidate, from the true board: the engine's one-pass value relative to the best
candidate, and a few facts the engine value does not express. A conditional logit is fitted on four
fifths of the games and scored on the rest in nats per move against an even spread.

  python move_model_fit.py POSITIONS.jsonl.gz [LIMIT]
"""
import collections
import gzip
import json
import math
import subprocess
import sys

import numpy as np

sys.path.insert(0, 'src')
import chess  # noqa: E402
from referee import FowBoard, fow_moves, observation  # noqa: E402

ENGINE = 'sf-fast-sse2/src/stockfish'
NAMES = ['engine value below best', 'unseen attack on king', 'knight', 'bishop', 'rook', 'queen', 'king',
         'new attack on a piece', 'new attack on a loose piece', 'was attacked before', 'lands on attacked square',
         'lands on defended square', 'ranks forward / 7', 'steps closer to king / 7', 'castles', 'pawn double step']


def features(board, move, mover, value, best):
    defender = not mover
    piece = board.piece_type_at(move.from_square)
    was_attacked = board.is_attacked_by(defender, move.from_square)
    forward = (chess.square_rank(move.to_square) - chess.square_rank(move.from_square)) * (1 if mover else -1)
    their_king = board.king(defender)
    closer = (chess.square_distance(move.from_square, their_king) - chess.square_distance(move.to_square, their_king)) if their_king is not None else 0
    castles = board.is_castling(move)
    double = piece == chess.PAWN and abs(chess.square_rank(move.to_square) - chess.square_rank(move.from_square)) == 2
    board.push(move)
    king = board.king(defender)
    silent = 0
    if king is not None:
        attackers = list(board.attackers(mover, king))
        if attackers:
            view = observation(board, defender)
            silent = int(all(view[a] == '?' for a in attackers))
    targets = [s for s in board.attacks(move.to_square) if board.color_at(s) == defender and board.piece_type_at(s) not in (chess.PAWN, chess.KING)]
    loose = [s for s in targets if not board.is_attacked_by(defender, s)]
    lands_attacked = board.is_attacked_by(defender, move.to_square)
    lands_defended = board.is_attacked_by(mover, move.to_square)
    board.pop()
    return [value - best, silent, piece == chess.KNIGHT, piece == chess.BISHOP, piece == chess.ROOK, piece == chess.QUEEN, piece == chess.KING,
            bool(targets), bool(loose), was_attacked, lands_attacked, lands_defended, forward / 7, closer / 7, castles, double]


def main():
    limit = int(sys.argv[2]) if len(sys.argv) > 2 else 10 ** 9
    rows = []
    with gzip.open(sys.argv[1], 'rt') as handle:
        for line in handle:
            rows.append(json.loads(line))
            if len(rows) >= limit:
                break
    engine = subprocess.Popen([ENGINE], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1 << 20)

    def cmd(text):
        engine.stdin.write(text + '\n')
    for text in ('uci', 'setoption name Threads value 1', 'setoption name Hash value 16', 'setoption name MultiPV value 256', 'ucinewgame', 'isready'):
        cmd(text)
    engine.stdin.flush()
    while engine.stdout.readline().strip() != 'readyok':
        pass
    data, skipped = [], collections.Counter()
    for row in rows:
        if row['before'] != row['after']:
            skipped['move was seen'] += 1
            continue
        board = FowBoard(row['fen'])
        mover = board.turn
        king = board.king(not mover)
        if king is None or board.is_attacked_by(mover, king):
            skipped['king could be taken'] += 1
            continue
        cmd('position fen ' + row['fen'])
        cmd('evalmoves')
        engine.stdin.flush()
        scores = {}
        while True:
            line = engine.stdout.readline()
            if not line or line.startswith('bestmove'):
                break
            if line.startswith('info ') and ' pv ' in line and ' score ' in line:
                t = line.split()
                kind, v = t[t.index('score') + 1], int(t[t.index('score') + 2])
                scores[t[t.index('pv') + 1]] = math.tanh((v if kind == 'cp' else (100000 if v > 0 else -100000)) / 600)
        candidates = []
        for move in fow_moves(board):
            board.push(move)
            same = observation(board, not mover) == row['before']
            board.pop()
            if same:
                candidates.append(move)
        ucis = [m.uci() for m in candidates]
        if row['move'] not in ucis or len(candidates) < 2:
            skipped['played move not among unseen candidates'] += 1
            continue
        values = [scores.get(u, -1.) for u in ucis]
        best = max(values)
        x = np.array([features(board, m, mover, v, best) for m, v in zip(candidates, values)], dtype=float)
        data.append((row['game'], row['mover'], x, ucis.index(row['move'])))
    cmd('quit')
    engine.stdin.flush()
    print(f'{len(data)} positions with an unseen move (skipped: {dict(skipped)}); mean unseen candidates {np.mean([len(d[2]) for d in data]):.1f}')
    games = sorted({d[0] for d in data})
    test_games = set(games[::5])
    train = [d for d in data if d[0] not in test_games]
    test = [d for d in data if d[0] in test_games]

    def loss(w, items, columns):
        total, grad = 0., np.zeros(len(columns))
        for _, _, x, y in items:
            z = x[:, columns] @ w
            z -= z.max()
            p = np.exp(z)
            p /= p.sum()
            total -= math.log(max(p[y], 1e-12))
            grad += p @ x[:, columns] - x[y, columns]
        return total / len(items), grad / len(items)

    def fit(columns):
        w = np.zeros(len(columns))
        w[0] = 5. if columns[0] == 0 else 0.
        rate = 2.
        value, grad = loss(w, train, columns)
        for _ in range(300):
            step = w - rate * grad
            new_value, new_grad = loss(step, train, columns)
            if new_value < value:
                w, value, grad, rate = step, new_value, new_grad, rate * 1.2
            else:
                rate *= .5
                if rate < 1e-4:
                    break
        return w

    even = np.mean([math.log(len(d[2])) for d in test])
    print(f'held out: {len(test)} positions from {len(test_games)} games; an even spread costs {even:.3f} nats per move')
    for label, columns in (('engine value only', [0]), ('engine value + unseen king attack', [0, 1]), ('all features', list(range(len(NAMES))))):
        w = fit(columns)
        value, _ = loss(w, test, columns)
        print(f'  {label:36s} {value:.3f} nats per move, {even - value:+.3f} better than even ({math.exp(even - value):.2f} times likelier)')
        if len(columns) > 2:
            for name, weight in zip(NAMES, w):
                print(f'      {name:32s} {weight:+.2f}   (times {math.exp(weight):.2f} when present)' if name != NAMES[0] else f'      {name:32s} {weight:+.2f}   (temperature {1 / weight:.3f})')
            by = collections.defaultdict(list)
            for d in test:
                z = d[2][:, columns] @ w
                z -= z.max()
                p = np.exp(z) / np.exp(z).sum()
                by[d[1] if d[1] in ('Greek Gift', 'Strongly Invisible', 'Knight Vision', 'Fogitos') else 'others'].append(math.log(len(d[2])) + math.log(max(p[d[3]], 1e-12)))
            print('      gain over even by mover: ' + ', '.join(f'{k} {np.mean(v):+.2f} (n={len(v)})' for k, v in sorted(by.items())))
            json.dump(dict(names=NAMES, weights=list(map(float, w))), open('runs/move_model_weights.json', 'w'), indent=1)


if __name__ == '__main__':
    main()

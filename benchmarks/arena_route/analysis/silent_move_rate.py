#!/usr/bin/env python3
"""How often do bots play a move that attacks the enemy king unseen, when such a move exists?

For a sample of arena positions: the legal moves after which the opponent's king is attacked by
pieces none of which the opponent can see; whether one was played; and the resulting likelihood
ratio against an average move (how much likelier a board is, given that such a move led to it).

  .venv/bin/python silent_move_rate.py data/quality-games-2026-11-23 [NAME ...]
"""
import collections
import gzip
import json
from pathlib import Path
import random
import sys

import chess

sys.path.insert(0, str(Path.cwd() / 'vendor' / 'mit-starter'))
from referee import FowBoard, fow_moves, observation  # noqa: E402

FILE = 'arena-top30-v4plus.jsonl.gz'


def silent(board, mover):
    """After the mover's move: is the other king attacked with no attacker visible to its owner?"""
    king = board.king(not mover)
    if king is None:
        return False
    attackers = list(board.attackers(mover, king))
    if not attackers:
        return False
    view = observation(board, not mover)
    seen = view if isinstance(view, str) else view.get('board', view)
    return all(seen[a] == '?' for a in attackers)


def main():
    corpus = Path(sys.argv[1])
    names = sys.argv[2:] or ['Greek Gift', 'Fogitos']
    rng = random.Random(5)
    S = collections.defaultdict(collections.Counter)
    with gzip.open(corpus / FILE, 'rt') as handle:
        for line in handle:
            if rng.random() > .08:
                continue
            game = json.loads(line)
            board = FowBoard()
            moves = game['moves']
            for ply, uci in enumerate(moves):
                mover = board.turn
                side = 'white' if mover else 'black'
                name = game['players'][side]['name']
                keys = [k for k in (name if name in names else None, 'all') if k]
                played = board.parse_uci(uci)
                if 10 <= ply < 120 and ply < len(moves) - 1:
                    legal = fow_moves(board)
                    options = []
                    for move in legal:
                        board.push(move)
                        own = board.king(mover)
                        if own is not None and not board.is_attacked_by(not mover, own) and silent(board, mover):
                            options.append(move)
                        board.pop()
                    for k in keys:
                        s = S[k]
                        s['turns'] += 1
                        if options:
                            s['available'] += 1
                            s['options'] += len(options)
                            s['legal'] += len(legal)
                            s['taken'] += played in options
                board.push(played)
    print(f"{'bot':20s}{'turns':>8s}{'unseen attack available':>25s}{'options when available':>24s}{'legal moves':>13s}{'one was played':>16s}{'by chance':>11s}{'times likelier than an average move':>37s}")
    for k in names + ['all']:
        s = S[k]
        if not s['available']:
            continue
        a = s['available']
        chance = s['options'] / s['legal']
        rate = s['taken'] / a
        per_move = rate / (s['options'] / a)          # probability of one specific such move
        print(f"{k:20s}{s['turns']:8d}{100 * a / s['turns']:24.1f}%{s['options'] / a:24.2f}{s['legal'] / a:13.1f}{100 * rate:15.1f}%{100 * chance:10.1f}%{per_move / (1 / (s['legal'] / a)):37.1f}")


if __name__ == '__main__':
    main()

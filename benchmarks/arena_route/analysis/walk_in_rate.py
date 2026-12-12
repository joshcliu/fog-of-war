#!/usr/bin/env python3
"""How often does each bot move a piece onto a square an enemy piece attacks, and how safely?

For every move of a knight, bishop, rook or queen (captures included), on the true board after the
move: is the piece attacked by an enemy piece the mover cannot see, by one it can see, or not at all;
is it defended; and is some attacker cheaper than it. Also what the opponent then did.

  .venv/bin/python walk_in_rate.py data/quality-games-2026-11-23 [NAME ...]
"""
import collections
import gzip
import json
from pathlib import Path
import sys

import chess

sys.path.insert(0, str(Path.cwd() / 'vendor' / 'mit-starter'))
from referee import FowBoard  # noqa: E402

FILES = ('arena-top30-v4plus.jsonl.gz', 'arena-top30-earlier.jsonl.gz')
VALUE = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 0}
PIECES = (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN)


def main():
    corpus = Path(sys.argv[1])
    names = sys.argv[2:] or ['Greek Gift', 'Fogitos']
    S = collections.defaultdict(collections.Counter)
    for name in FILES:
        with gzip.open(corpus / name, 'rt') as handle:
            for line in handle:
                game = json.loads(line)
                moves, frames, players = game['moves'], game['frames'], game['players']
                board = FowBoard()
                for ply, uci in enumerate(moves):
                    mover = board.turn
                    side = 'white' if mover else 'black'
                    p = players[side]
                    keys = [k for k in (p['name'] if p['name'] in names else None,
                                        'Fogitos v7+' if p['name'] == 'Fogitos' and p['version'] >= 7 else None,
                                        'field' if p['name'] != 'Greek Gift' else None) if k]
                    move = board.parse_uci(uci)
                    kind = board.piece_type_at(move.from_square)
                    board.push(move)
                    if kind not in PIECES or ply + 1 >= len(frames) or ply < 8 or ply >= 100:
                        continue
                    square = move.to_square
                    if board.piece_at(square) is None:
                        continue
                    attackers = list(board.attackers(not mover, square))
                    view, truth = frames[ply + 1][side], frames[ply + 1]['board']     # what the mover sees after moving
                    unseen = [a for a in attackers if view[a] != truth[a]]
                    defended = bool(board.attackers(mover, square))
                    cheaper = any(VALUE[board.piece_type_at(a)] < VALUE[kind] for a in attackers)
                    taken = ply + 1 < len(moves) and chess.parse_square(moves[ply + 1][2:4]) == square
                    for k in keys:
                        s = S[k]
                        s['moves'] += 1
                        if not attackers:
                            s['safe'] += 1
                            continue
                        tag = 'unseen' if unseen and len(unseen) == len(attackers) else 'seen'
                        s[tag] += 1
                        s[tag + ' defended'] += defended
                        s[tag + ' hanging'] += (not defended) or cheaper
                        s[tag + ' taken'] += taken
                        s[tag + ' hanging taken'] += taken and ((not defended) or cheaper)
                        s[tag + ' value hanging'] += VALUE[kind] if ((not defended) or cheaper) else 0
    print(f"{'bot':20s}{'piece moves':>12s}{'onto unseen attack':>20s}{'  of those: defended':>21s}{'hanging':>9s}{'captured':>10s}{'hanging and captured':>22s}{'onto seen attack':>18s}{'hanging':>9s}{'captured':>10s}")
    for k in names + ['Fogitos v7+', 'field']:
        s = S[k]
        if not s['moves']:
            continue
        u, v = max(s['unseen'], 1), max(s['seen'], 1)
        print(f"{k:20s}{s['moves']:12d}{100 * s['unseen'] / s['moves']:19.1f}%{100 * s['unseen defended'] / u:20.0f}%{100 * s['unseen hanging'] / u:8.0f}%"
              f"{100 * s['unseen taken'] / u:9.0f}%{100 * s['unseen hanging taken'] / s['moves']:21.2f}%{100 * s['seen'] / s['moves']:17.1f}%"
              f"{100 * s['seen hanging'] / v:8.0f}%{100 * s['seen taken'] / v:9.0f}%")


if __name__ == '__main__':
    main()

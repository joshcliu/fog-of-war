#!/usr/bin/env python3
"""Census of unseen attacks on the king ("silent checks") in the saved top-30 arena games.

A silent check is a position, after one side's move, where the other side's king is
attacked and none of the attacking pieces is visible in that side's own observation.
For each team this reports how often it faces and delivers them, and how often the
defender's very next move leaves its king capturable.

  .venv/bin/python benchmarks/arena_route/silent_checks.py data/quality-games-2026-11-23
"""
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path
import sys

import chess

FILES = ('arena-top30-v4plus.jsonl.gz', 'arena-top30-earlier.jsonl.gz')
NAMED = ('Greek Gift', 'Knight Vision', 'Farsight', 'Strongly Invisible', 'Crimson Fog',
         'Decent Chess Bot', 'duck')
VALUE = dict(p=1, n=3, b=3, r=5, q=9, k=0)


def board_of(text, turn):
    board = chess.Board(None)
    for square, piece in enumerate(text):
        if piece.isalpha():
            board.set_piece_at(square, chess.Piece.from_symbol(piece))
    board.turn = turn
    return board


def material(text, white):
    return sum(VALUE[c.lower()] for c in text if c.isalpha() and c.isupper() == white)


def team(player):
    if player['name'] == 'Fogitos':
        return 'Fogitos v5-v7' if player['version'] >= 5 else None
    return player['name'] if player['name'] in NAMED else 'other top-30'


def main():
    corpus = Path(sys.argv[1])
    games, defend, attack = Counter(), defaultdict(Counter), defaultdict(Counter)
    for name in FILES:
        with gzip.open(corpus / name, 'rt') as handle:
            for line in handle:
                game = json.loads(line)
                frames, moves = game['frames'], game['moves']
                teams = {True: team(game['players']['white']), False: team(game['players']['black'])}
                for white in (True, False):
                    if teams[white]:
                        games[teams[white]] += 1
                for ply in range(len(moves) - 1):
                    mover = ply % 2 == 0
                    defender = not mover
                    after = frames[ply + 1]['board']
                    board = board_of(after, defender)
                    king = board.king(defender)
                    attackers = list(board.attackers(mover, king)) if king is not None else []
                    if not attackers:
                        continue
                    view = frames[ply + 1]['white' if defender else 'black']
                    kind = 'visible' if any(view[s] == after[s] for s in attackers) else 'silent'
                    lost = (ply + 1 == len(moves) - 1 and game['reason'] == 'King capturable'
                            and (game['result'] == '1-0') == mover)
                    if teams[mover]:
                        attack[teams[mover]][kind] += 1
                        attack[teams[mover]][kind + ' won'] += lost
                    row = defend[teams[defender]] if teams[defender] else None
                    if row is None:
                        continue
                    row[kind] += 1
                    row[kind + ' lost'] += lost
                    if kind != 'silent':
                        continue
                    safe = False
                    for reply in board.pseudo_legal_moves:
                        board.push(reply)
                        square = board.king(defender)
                        safe = square is not None and not board.is_attacked_by(mover, square)
                        board.pop()
                        if safe:
                            break
                    if safe:
                        row['escapable'] += 1
                        row['escapable lost'] += lost
                    if material(after, defender) - material(after, mover) >= -1:
                        row['level'] += 1
                        row['level lost'] += lost

    def rate(row, key):
        return f"{100 * row[key + ' lost'] / row[key]:.1f}%" if row[key] else '-'

    print(f"{'team':20s}{'games':>7}{'faced/game':>11}{'lost at once':>13}{'escapable':>10}"
          f"{'lost|escapable':>15}{'lost|level':>11}{'given/game':>11}{'won at once':>12}")
    for name in (*NAMED, 'Fogitos v5-v7', 'other top-30'):
        d, a, n = defend[name], attack[name], games[name]
        if not n:
            continue
        won = f"{100 * a['silent won'] / a['silent']:.1f}%" if a['silent'] else '-'
        print(f"{name:20s}{n:7d}{d['silent'] / n:11.2f}{rate(d, 'silent'):>13}"
              f"{100 * d['escapable'] / max(1, d['silent']):9.0f}%{rate(d, 'escapable'):>15}"
              f"{rate(d, 'level'):>11}{a['silent'] / n:11.2f}{won:>12}")


if __name__ == '__main__':
    main()

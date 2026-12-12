#!/usr/bin/env python3
"""What the victim could have known about a piece that captured unseen.

For every exchange a side lost to a capturing piece it could not see at its previous
decision, trace that piece back:

  seen there before   the victim saw it on that very square after it arrived, then lost sight
  just arrived        it reached the square on the opponent's latest move and was never seen there
  sat unseen          it reached the square earlier and was never seen there
  never moved         it has stood on its starting square all game (never seen there)

  .venv/bin/python unseen_capturers.py data/quality-games-2026-11-23 [NAME ...]
"""
import collections
import gzip
import json
from pathlib import Path
import sys

import chess

sys.path.insert(0, str(Path.cwd() / 'vendor' / 'mit-starter'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from referee import FowBoard  # noqa: E402
from material_flow import exchanges, FILES, PHASES, phase  # noqa: E402

KINDS = ('seen there before', 'just arrived', 'sat unseen', 'never moved')


def trace(game, e):
    moves, frames = game['moves'], game['frames']
    ply = e['ply']
    square = chess.parse_square(moves[ply][:2])
    victim = 'white' if e['victim'] else 'black'
    arrived = None
    for q in range(ply - 2, -1, -2):                 # the capturer's own earlier moves
        if chess.parse_square(moves[q][2:4]) == square:
            arrived = q
            break
        # castling moves the rook without naming its square; treat a king move of two files as arrival
    first = (arrived + 1) if arrived is not None else 0
    seen_before = any(frames[k][victim][square] == frames[k]['board'][square] and frames[k]['board'][square] not in '-'
                      for k in range(first, ply - 1))
    if seen_before:
        return 'seen there before'
    if arrived is None:
        return 'never moved'
    return 'just arrived' if arrived == ply - 2 else 'sat unseen'


def main():
    corpus = Path(sys.argv[1])
    names = sys.argv[2:] or ['Greek Gift', 'Fogitos']
    pawns = collections.defaultdict(lambda: collections.defaultdict(float))
    count = collections.defaultdict(collections.Counter)
    played = collections.Counter()
    for name in FILES:
        with gzip.open(corpus / name, 'rt') as handle:
            for line in handle:
                game = json.loads(line)
                keys = {}
                for side in ('white', 'black'):
                    p = game['players'][side]
                    k = [p['name'] if p['name'] in names else None, 'field' if p['name'] != 'Greek Gift' else None,
                         'Fogitos v7+' if p['name'] == 'Fogitos' and p['version'] >= 7 else None]
                    keys[side] = [x for x in k if x]
                    for x in keys[side]:
                        played[x] += 1
                events, _ = exchanges(game)
                for e in events:
                    if e.get('seen') is not False or e['net'] >= 0:
                        continue
                    kind = trace(game, e) + (' | stood' if e['stood'] else ' | walked in')
                    for x in keys['white' if e['victim'] else 'black']:
                        pawns[x][kind] -= e['net']
                        count[x][kind] += 1
    for x in names + ['Fogitos v7+', 'field']:
        if not played[x]:
            continue
        total = sum(pawns[x].values())
        print(f'\n{x}: {played[x]} games, {total / played[x]:.2f} pawns per game lost to unseen capturers')
        for how in ('stood', 'walked in'):
            for kind in KINDS:
                k = f'{kind} | {how}'
                print(f'  {how:10s} {kind:20s} {pawns[x][k] / played[x]:6.2f} pawns per game  '
                      f'{100 * pawns[x][k] / max(total, 1e-9):5.1f}%   {count[x][k] / played[x]:.2f} exchanges per game')


if __name__ == '__main__':
    main()

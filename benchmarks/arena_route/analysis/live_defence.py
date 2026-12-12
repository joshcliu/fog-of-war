#!/usr/bin/env python3
"""How does the candidate fare in its own games when its king comes under attack, and on material?

  python live_defence.py RUN [RUN ...]

From the saved games of each run, at every candidate turn where an enemy man attacks its king: was any
attacker visible to it, and did its reply leave the king capturable (the game ends there)? Also how the
candidate's losses ended, the same counts for the opponent's turns, and the candidate's material lead
at plies 40, 60 and 80.
"""
import collections
import glob
import gzip
import json
import sys

import chess

VALUE = {'p': 1, 'n': 3, 'b': 3, 'r': 5, 'q': 9}


def position(text, turn):
    board = chess.Board(None)
    for square, symbol in enumerate(text):
        if symbol not in '-?':
            board.set_piece_at(square, chess.Piece.from_symbol(symbol))
    board.turn = turn
    return board


def main():
    for run in sys.argv[1:]:
        rows = {(r['arm'], r['pair'], r['color']): r for r in map(json.loads, open(f'{run}/rows.jsonl')) if not r.get('infra')}
        c = collections.Counter()
        leads = collections.defaultdict(list)
        for (arm, pair, color), row in rows.items():
            paths = glob.glob(f'{run}/games/{arm}-{pair:03d}-{color}.json.gz')
            if not paths:
                continue
            frames = json.load(gzip.open(paths[0], 'rt'))['frames']
            ours = color == 'white'
            c['games'] += 1
            c['points2'] += int(2 * row['points'])
            last = len(frames) - 1                       # the game ended with the move leading to this frame
            decisive = row.get('reason') == 'King capturable'
            for ply in (40, 60, 80):
                if len(frames) > ply:
                    lead = sum(VALUE.get(x.lower(), 0) * (1 if x.isupper() else -1) for x in frames[ply]['board']) * (1 if ours else -1)
                    leads[ply].append(lead)
            for ply in range(len(frames) - 1):          # the side to move at this frame
                mover = ply % 2 == 0
                who = 'we' if mover == ours else 'they'
                board = position(frames[ply]['board'], mover)
                king = board.king(mover)
                if king is None:
                    continue
                attackers = list(board.attackers(not mover, king))
                if not attackers:
                    continue
                view = frames[ply]['white' if mover else 'black']
                silent = all(view[a] == '?' for a in attackers)
                lost = decisive and ply == last - 1
                key = f"{who} {'unseen' if silent else 'seen'}"
                c[key] += 1
                c[key + ' lost'] += lost
            if decisive:
                loser_is_us = row['points'] == 0
                ply = last - 1
                mover = ply % 2 == 0
                board = position(frames[ply]['board'], mover)
                king = board.king(mover)
                attacked = king is not None and bool(board.attackers(not mover, king))
                c[('our' if loser_is_us else 'their') + (' loss: king was under attack' if attacked else ' loss: walked into attack')] += 1
        n = c['games']
        print(f"{run}: {n} games, {50 * c['points2'] / n:.1f}%")
        for who in ('we', 'they'):
            for kind in ('unseen', 'seen'):
                k = f'{who} {kind}'
                if c[k]:
                    print(f"  {who} under {kind} king attack: {c[k]} turns ({c[k] / n:.2f} a game), king lost at once on {c[k + ' lost']} ({100 * c[k + ' lost'] / c[k]:.1f}%)")
        print(f"  our losses: king already under attack {c['our loss: king was under attack']}, walked into attack {c['our loss: walked into attack']} "
              f"({c['our loss: king was under attack'] / n:.3f} and {c['our loss: walked into attack'] / n:.3f} a game); "
              f"their losses: {c['their loss: king was under attack']} and {c['their loss: walked into attack']} "
              f"({c['their loss: king was under attack'] / n:.3f} and {c['their loss: walked into attack'] / n:.3f} a game)")
        print('  mean material lead: ' + ', '.join(f'ply {ply}: {sum(v) / len(v):+.2f} (n={len(v)})' for ply, v in sorted(leads.items())))


if __name__ == '__main__':
    main()

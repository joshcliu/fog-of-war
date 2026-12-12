#!/usr/bin/env python3
"""One player's observations, own moves and true boards from saved arena games, for belief_check.

For each chosen game and each side: "G id side", then the events that side's bot would receive.
A "T fen" line follows the observation that starts each of the player's turns. Only games taken
by --every (default: every seventh game, the ones held out of the move-model fit) are written.

  python belief_events.py GAMES.jsonl.gz [--every 7] [--limit 200] [--max-ply 80] [--opponent NAME] > events.txt

--opponent keeps only the side playing against the bot of that name. --risk adds an "R move square" query
before each own move (square: where the opponent captured on its reply, -1 if it did not), for belief_check's
report of how likely the belief held an attack on each of the player's pieces.

Run next to referee.py (adds `src` to the import path).
"""
import argparse
import gzip
import json
import sys

sys.path.insert(0, 'src')
from referee import FowBoard  # noqa: E402


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('games')
    parser.add_argument('--every', type=int, default=7)
    parser.add_argument('--limit', type=int, default=200)
    parser.add_argument('--max-ply', type=int, default=80)
    parser.add_argument('--opponent', default='')
    parser.add_argument('--risk', action='store_true')
    args = parser.parse_args()
    written = 0
    with gzip.open(args.games, 'rt') as handle:
        for number, line in enumerate(handle):
            if number % args.every or written >= args.limit:
                continue
            game = json.loads(line)
            if args.opponent and args.opponent not in (game['players']['white']['name'], game['players']['black']['name']):
                continue
            moves, frames = game['moves'], game['frames']
            board = FowBoard()
            fens, captured = [board.fen(en_passant='fen')], []
            try:
                for uci in moves:
                    step = board.parse_uci(uci)
                    captured.append(step.to_square if board.is_capture(step) else -1)
                    board.push(step)
                    fens.append(board.fen(en_passant='fen'))
            except Exception:
                continue
            last = min(len(moves), args.max_ply)
            for side, first in (('white', 0), ('black', 1)):
                if args.opponent and game['players']['black' if side == 'white' else 'white']['name'] != args.opponent:
                    continue
                out = [f'G {number} {side[0]}', f'O {frames[0][side]}']
                if first:
                    out.append(f'O {frames[1][side]}')
                for ply in range(first, last, 2):         # the player moves at this ply
                    out.append(f'T {fens[ply]}')
                    if args.risk:                         # also for the game's last move, which has no reply
                        out.append(f'R {moves[ply]} {captured[ply + 1] if ply + 1 < len(moves) else -1}')
                    out.append(f'A {moves[ply]}')
                    out.append(f'O {frames[ply + 1][side]}')
                    if ply + 2 <= len(moves) and ply + 2 < len(frames):
                        out.append(f'O {frames[ply + 2][side]}')
                print('\n'.join(out))
            written += 1


if __name__ == '__main__':
    main()

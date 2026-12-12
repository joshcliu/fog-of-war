#!/usr/bin/env python3
"""Positions and moves from saved arena games, as input for the move-model feature extractor.

Every move of every game becomes one line: the position before it (FEN), the move, and the square
the previous move landed on. A second file keeps, line for line, the game number, ply, mover's name
and version, so that rows can be split by game and by bot.

  python prepare_data.py OUT_PREFIX GAMES.jsonl.gz [GAMES.jsonl.gz ...]

Run next to referee.py (adds `src` to the import path).
"""
import gzip
import json
import sys

sys.path.insert(0, 'src')
import chess  # noqa: E402
from referee import FowBoard  # noqa: E402


def main():
    prefix, files = sys.argv[1], sys.argv[2:]
    games = moves = bad = 0
    with open(prefix + '.tsv', 'w') as rows, open(prefix + '.meta.tsv', 'w') as meta:
        for name in files:
            with gzip.open(name, 'rt') as handle:
                for line in handle:
                    game = json.loads(line)
                    players = game['players']
                    board = FowBoard()
                    previous = -1
                    try:
                        for ply, uci in enumerate(game['moves']):
                            move = board.parse_uci(uci)
                            side = 'white' if board.turn else 'black'
                            rows.write(f"{board.fen(en_passant='fen')}\t{uci}\t{previous}\n")
                            meta.write(f"{games}\t{ply}\t{players[side]['name']}\t{players[side]['version']}\t{players[side].get('rank', 0)}\n")
                            previous = move.to_square
                            board.push(move)
                            moves += 1
                    except Exception:  # an unreadable game ends here; rows already written stay paired
                        bad += 1
                    games += 1
    print(f'{games} games, {moves} moves, {bad} games cut short', file=sys.stderr)


if __name__ == '__main__':
    main()

#!/usr/bin/env python3
"""The candidate's observations, own moves and true boards from the saved games of a study, for belief_check,
with an "R move square" query before each own move: square is where the opponent captured on its reply (-1 if
it did not capture).

  python game_events.py RUN ARM [LIMIT] > events.txt

Run next to referee.py (adds `src` to the import path).
"""
import glob
import gzip
import json
import sys

sys.path.insert(0, 'src')
from referee import FowBoard  # noqa: E402


def main():
    run, arm = sys.argv[1], sys.argv[2]
    limit = int(sys.argv[3]) if len(sys.argv) > 3 else 10 ** 9
    for number, path in enumerate(sorted(glob.glob(f'{run}/games/{arm}-*.json.gz'))[:limit]):
        game = json.load(gzip.open(path, 'rt'))
        frames = game['frames']
        moves = [f['move'] for f in frames[1:]]
        side = 'white' if '-white.' in path else 'black'
        first = 0 if side == 'white' else 1
        board = FowBoard()
        fens, captured = [board.fen(en_passant='fen')], []
        try:
            for uci in moves:
                move = board.parse_uci(uci)
                captured.append(move.to_square if board.is_capture(move) else -1)
                board.push(move)
                fens.append(board.fen(en_passant='fen'))
        except Exception:
            continue
        name = path.split('/')[-1].split('.')[0]
        out = [f'G {name} {side[0]}', f'O {frames[0][side]}']
        if first:
            out.append(f'O {frames[1][side]}')
        for ply in range(first, len(moves), 2):
            out.append(f'T {fens[ply]}')
            if ply + 1 < len(moves):
                out.append(f'R {moves[ply]} {captured[ply + 1]}')
            out.append(f'A {moves[ply]}')
            out.append(f'O {frames[ply + 1][side]}')
            if ply + 2 < len(frames):
                out.append(f'O {frames[ply + 2][side]}')
        print('\n'.join(out))


if __name__ == '__main__':
    main()

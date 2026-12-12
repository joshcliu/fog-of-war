#!/usr/bin/env python3
"""The OPPONENT's observations, own moves and true boards from the saved games of a study, for belief_check:
what a bot in the opponent's seat could know about the candidate's men.

  python opp_events.py RUN ARM [LIMIT] > events.txt

Game files are RUN/games/ARM-NNN-COLOR.json.gz, COLOR being the candidate's colour; the events are those of
the other colour. LIMIT counts game files (two per pair). Run next to referee.py (adds `src` to the path).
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
    for path in sorted(glob.glob(f'{run}/games/{arm}-*.json.gz'))[:limit]:
        game = json.load(gzip.open(path, 'rt'))
        frames = game['frames']
        moves = [f['move'] for f in frames[1:]]
        side = 'black' if '-white.' in path else 'white'      # the opponent's colour
        first = 0 if side == 'white' else 1
        board = FowBoard()
        fens = [board.fen(en_passant='fen')]
        try:
            for uci in moves:
                board.push(board.parse_uci(uci))
                fens.append(board.fen(en_passant='fen'))
        except Exception:
            continue
        name = path.split('/')[-1].split('.')[0]
        out = [f'G {name} {side[0]}', f'O {frames[0][side]}']
        if first:
            out.append(f'O {frames[1][side]}')
        for ply in range(first, len(moves), 2):
            out.append(f'T {fens[ply]}')
            out.append(f'A {moves[ply]}')
            out.append(f'O {frames[ply + 1][side]}')
            if ply + 2 < len(frames):
                out.append(f'O {frames[ply + 2][side]}')
        print('\n'.join(out))


if __name__ == '__main__':
    main()

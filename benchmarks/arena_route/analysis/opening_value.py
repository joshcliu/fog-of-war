#!/usr/bin/env python3
"""Which openings give the fixed-search bot an early material edge?

For every game where a fixed-search bot plays a given colour, group by its own first moves (and
what it could see) and report its score and its material lead at plies 20 and 40.

  opening_value.py RUN [RUN ...]
"""
import collections
import glob
import gzip
import json
import statistics as st
import sys

VALUE = dict(p=1, n=3, b=3, r=5, q=9, k=0)
FIXED_OPPONENT_RUNS = ('rc-confirm', 'grow-v1', 'next-v1', 'roots-v2', 'roots-v3')   # opponent is stock v7


def material(board, white):
    return sum(VALUE[c.lower()] for c in board if c.isalpha() and c.isupper() == white)


def main():
    lines = {True: collections.defaultdict(list), False: collections.defaultdict(list)}
    for run in sys.argv[1:]:
        both = not any(name in run for name in FIXED_OPPONENT_RUNS)       # opponent is also a fixed-search bot
        for row_file in glob.glob(f'{run}/games/*.row.json'):
            row = json.load(open(row_file))
            if row['arm'] == 'plain':
                continue
            replay = json.load(gzip.open(row_file[:-9] + '.json.gz', 'rt'))
            frames = replay['frames']
            moves = [f['move'] for f in frames[1:]]
            if len(moves) < 41:
                continue
            white_points = 1.0 if replay['result'] == '1-0' else 0.0 if replay['result'] == '0-1' else .5
            seats = [row['color'] == 'white'] + ([row['color'] != 'white'] if both else [])
            for white in seats:
                own = moves[(0 if white else 1)::2][:3]
                lead = lambda ply: material(frames[ply]['board'], white) - material(frames[ply]['board'], not white)
                record = (white_points if white else 1 - white_points, lead(20), lead(40))
                for depth in (1, 2, 3):
                    key = ' '.join(own[:depth]) if white else moves[0] + ' | ' + ' '.join(own[:depth])
                    lines[white][(depth, key)].append(record)
    for white in (True, False):
        print('\n' + ('As White: own first moves' if white else 'As Black: White first move | own first moves'))
        for depth in (1, 2, 3):
            rows = [(k[1], v) for k, v in lines[white].items() if k[0] == depth and len(v) >= 60]
            for key, v in sorted(rows, key=lambda kv: -len(kv[1]))[:9]:
                print(f"  {key:32s} n={len(v):4d}  score {100 * st.mean(x[0] for x in v):5.1f}%  "
                      f"material at ply 20 {st.mean(x[1] for x in v):+.2f}  at ply 40 {st.mean(x[2] for x in v):+.2f}")


if __name__ == '__main__':
    main()

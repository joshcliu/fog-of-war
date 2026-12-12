#!/usr/bin/env python3
"""Does a trimmed belief go with worse results once material is held equal?

  python belief_outcome.py SIDE ARMS RUN [RUN ...]

Per game that reached ply 80, for SIDE (candidate or opponent): whether its belief had been trimmed (approximateBelief)
at any search up to ply 60, its material lead at ply 60 (pawn 1, knight and bishop 3, rook 5, queen 9; from the saved
replay's position), and the other side's men left at ply 60. Prints the side's score by trimmed or not within each
band of lead, and within bands of the other side's men left; then, for trimmed games, the score by how early the
trimming began.
"""
import collections
import glob
import gzip
import json
import os
import sys

VALUE = {'p': 1, 'n': 3, 'b': 3, 'r': 5, 'q': 9}


def placement(frame):
    for key in ('fen', 'board', 'position'):
        if isinstance(frame.get(key), str):
            return frame[key].split()[0]
    raise KeyError(sorted(frame))


def main():
    side, arms, runs = sys.argv[1], sys.argv[2], sys.argv[3:]
    arms = None if arms == '*' else set(arms.split(','))
    rows = []
    for run in runs:
        for path in sorted(glob.glob(f'{run}/games/*.row.json')):
            row = json.load(open(path))
            if row.get('infra') or (arms and row['arm'] not in arms) or int(row['plies']) < 80:
                continue
            stem = path[:-9]
            try:
                frames = json.load(gzip.open(stem + '.json.gz', 'rt'))['frames']
                recs = [json.loads(l) for l in open(f"{run}/metrics/{os.path.basename(stem)}.{side}.jsonl") if l.strip()]
            except OSError:
                continue
            recs = [r.get('metrics', r) for r in recs]
            white = (row['color'] == 'white') == (side == 'candidate')
            first = None
            for m in recs:
                if m.get('seq') is None:
                    continue
                ply = 2 * m['seq'] - (1 if white else 0)
                if ply <= 60 and m.get('approximateBelief') and first is None:
                    first = ply
            board = placement(frames[60])
            total = sum(VALUE.get(c.lower(), 0) * (1 if c.isupper() else -1) for c in board)
            lead = total if white else -total
            other = sum(1 for c in board if c.isalpha() and c.isupper() != white)
            points = float(row['points']) if side == 'candidate' else 1 - float(row['points'])
            rows.append((first, lead, other, points))
    cell = lambda v: f"{len(v):4d} games {100 * sum(x[3] for x in v) / len(v):5.1f}%" if v else '   none        '
    print(f'{side}, arms {",".join(sorted(arms)) if arms else "all"}: {len(rows)} games that reached ply 80')
    print('  lead at ply 60        exact to ply 60       trimmed by ply 60')
    for label, low, high in (('behind by 3+', -99, -3), ('within 2', -2, 2), ('ahead by 3+', 3, 99), ('all', -99, 99)):
        v = [r for r in rows if low <= r[1] <= high]
        print(f"  {label:14s}      {cell([r for r in v if r[0] is None])}      {cell([r for r in v if r[0] is not None])}")
    print("  other side's men at ply 60, games within 2 only")
    for label, low, high in (('13 or more', 13, 16), ('10 to 12', 10, 12), ('9 or fewer', 0, 9)):
        v = [r for r in rows if low <= r[2] <= high and -2 <= r[1] <= 2]
        print(f"  {label:14s}      {cell([r for r in v if r[0] is None])}      {cell([r for r in v if r[0] is not None])}")
    print('  trimmed games by the ply the trimming began (all leads; within 2)')
    for low, high in ((1, 20), (21, 30), (31, 40), (41, 50), (51, 60)):
        v = [r for r in rows if r[0] is not None and low <= r[0] <= high]
        print(f"  ply {low:2d}-{high:2d}          {cell(v)}      {cell([r for r in v if -2 <= r[1] <= 2])}")


if __name__ == '__main__':
    main()

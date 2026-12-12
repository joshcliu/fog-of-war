#!/usr/bin/env python3
"""How a team's lost arena games went wrong in material, from saved public replays.

  python arena_material_kinds.py TEAM REPLAY_DIR [REPLAY_DIR ...]

For each lost game: the turn, the first ply from which the team stays two points or more behind to the end
(pawn 1, knight and bishop 3, rook 5, queen 9; a ply counts with the two after it, so that an even exchange made
while already behind is not taken for the turn). The opponent's capture at that ply is put into a kind, from the
true positions and the team's own view before its preceding move (both in the replay):

  bad capture   our preceding move took a man on that square and was taken back
  walk-in       our preceding move went to that square without taking
  left          the man taken had not just moved
each "unseen" if the square the taker came from was hidden from us before our move, else "seen".
Games never two points behind for good are listed as "king lost from level".
"""
import collections
import json
import os
import sys

VAL = {'p': 1, 'n': 3, 'b': 3, 'r': 5, 'q': 9, 'k': 0}


def square(name):
    return (ord(name[0]) - 97) + 8 * (int(name[1]) - 1)


def main():
    team = sys.argv[1]
    rows = []
    for d in [a for a in sys.argv[2:] if not a.startswith('--')]:
        for f in sorted(os.listdir(d)):
            if not f.endswith('.json'):
                continue
            g = json.load(open(os.path.join(d, f)))
            if not isinstance(g, dict) or 'frames' not in g:
                continue
            white = g.get('white') == team
            if not white and g.get('black') != team:
                continue
            if (g['result'] == '1-0') == white or g['result'] == '1/2-1/2':
                continue
            colour = 'white' if white else 'black'
            fr = g['frames']
            lead = [sum(VAL.get(c.lower(), 0) * (1 if c.isupper() else -1) for c in x['board']) * (1 if white else -1) for x in fr]
            # An exchange lifts the count for a ply or two, so a ply counts as behind by the lowest of it and the next two.
            low = [min(lead[i:i + 3]) for i in range(len(lead))]
            start = next((i for i in range(len(lead)) if all(v <= -2 for v in low[i:])), None)
            turn = None if start is None else next((j for j in range(start, len(lead)) if lead[j] <= -2), None)
            version = g['whiteVersion' if white else 'blackVersion']
            other = g['black' if white else 'white']
            if turn is None or turn >= len(fr) - 2 or turn < 2:
                rows.append(dict(kind='king lost from level', v=version, opp=other, ply=len(fr) - 1, id=g['id'], lead=lead[-2]))
                continue
            theirs, ours = fr[turn].get('move'), fr[turn - 1].get('move')
            ours_turn = ((turn - 1) % 2 == 1) == white      # ply k is White's when k is odd
            if not theirs or not ours or not ours_turn:
                rows.append(dict(kind='other', v=version, opp=other, ply=turn, id=g['id'], lead=lead[turn]))
                continue
            at, origin = square(theirs[2:4]), square(theirs[0:2])
            before, view = fr[turn - 2]['board'], fr[turn - 2][colour]
            taken = fr[turn - 1]['board'][at]
            if square(ours[2:4]) == at:
                kind = 'bad capture' if before[at] != '-' else 'walk-in'
            else:
                kind = 'left'
            if taken == '-' or taken.isupper() != white:
                kind = 'other'
            sight = 'unseen' if view[origin] == '?' else 'seen'
            rows.append(dict(kind=f'{kind}, taker {sight}' if kind != 'other' else 'other', v=version, opp=other, ply=turn, id=g['id'],
                             man=taken.lower(), drop=lead[turn] - lead[turn - 2], moves=f'{ours} {theirs}', lead=lead[turn]))
    print(f'{team}: {len(rows)} lost games read')
    for kind, n in collections.Counter(r['kind'] for r in rows).most_common():
        sub = [r for r in rows if r['kind'] == kind]
        men = collections.Counter(r.get('man', '-') for r in sub)
        print(f'  {n:3d}  {kind:28s} median ply {sorted(r["ply"] for r in sub)[n // 2]:3d}; men ' + ', '.join(f'{k} {c}' for k, c in men.most_common()))
    if '--list' in sys.argv:
        for r in sorted(rows, key=lambda r: (r['kind'], r['ply'])):
            print('   ', r)


if __name__ == '__main__':
    main()

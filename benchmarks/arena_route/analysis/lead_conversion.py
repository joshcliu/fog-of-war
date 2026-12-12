#!/usr/bin/env python3
"""Per arm: how games stand on material at a given ply and how the candidate then scores.

  python lead_conversion.py PLY RUN[:ARM,...] [RUN...]

Material from the candidate's side on the true board after PLY plies (pawn 1, minor 3, rook 5, queen 9): ahead by
three or more, level within one, behind by three or more, and the rest. For each band: share of the arm's games
and the candidate's score in them. Games that ended before PLY are counted apart.
"""
import collections
import glob
import gzip
import json
import sys

VAL = {'p': 1, 'n': 3, 'b': 3, 'r': 5, 'q': 9, 'k': 0}


def main():
    ply = int(sys.argv[1])
    arms = collections.defaultdict(lambda: collections.defaultdict(list))
    for spec in sys.argv[2:]:
        run, _, wanted = spec.partition(':')
        wanted = set(wanted.split(',')) if wanted else None
        for path in glob.glob(f'{run}/games/*.json.gz'):
            name = path.rsplit('/', 1)[1][:-len('.json.gz')]
            arm, _, color = name.rsplit('-', 2)
            if wanted and arm not in wanted:
                continue
            try:
                game = json.load(gzip.open(path, 'rt'))
            except Exception:
                continue
            if game.get('result') not in ('1-0', '0-1', '1/2-1/2'):
                continue
            score = {'1-0': 1., '0-1': 0., '1/2-1/2': .5}[game['result']]
            if color == 'black':
                score = 1. - score
            frames = game['frames']
            if len(frames) <= ply:
                arms[arm]['ended earlier'].append(score)
                continue
            board = frames[ply]['board']
            lead = sum(VAL[c.lower()] for c in board if c.isupper()) - sum(VAL[c] for c in board if c.islower())
            if color == 'black':
                lead = -lead
            band = 'ahead 3+' if lead >= 3 else 'behind 3+' if lead <= -3 else 'level (within 1)' if abs(lead) <= 1 else 'two apart'
            arms[arm][band].append(score)
    bands = ('ahead 3+', 'level (within 1)', 'two apart', 'behind 3+', 'ended earlier')
    print(f'material after {ply} plies: share of games, score', ' | '.join(bands))
    for arm in sorted(arms):
        total = sum(len(v) for v in arms[arm].values())
        cells = []
        for band in bands:
            v = arms[arm].get(band, [])
            cells.append(f'{100 * len(v) / total:4.0f}% {100 * sum(v) / len(v):5.1f}%' if v else '   -      -')
        allv = [x for v in arms[arm].values() for x in v]
        print(f'{arm:7s} n={total:4d} all {100 * sum(allv) / total:5.1f}% | ' + ' | '.join(cells))


if __name__ == '__main__':
    main()

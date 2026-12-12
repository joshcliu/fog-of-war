#!/usr/bin/env python3
"""Is the chance our king check states true? Study games: the stated chance of the move played against what happened.

  python king_risk_calibration.py RUN [RUN ...] [--arms A,B]

For every move of ours with the king check's numbers (metrics kingRiskUsed: the share of the belief's weight on which the
move played leaves our king capturable): the stated chance, and whether the move did leave the king capturable on
the real board (the game's next frame: the arena ends a game there). By bucket of the stated chance: moves, the mean
stated chance, the share that came true, the king losses. Then the turns on which an unseen man attacks our king now
(the real board): how many, how often the move played left it there, and the stated chance of that move.
Reads runs/RUN/games and runs/RUN/metrics only.
"""
import collections
import gzip
import json
import os
import sys

import chess

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from arena_blind_exposure import to_board  # noqa: E402

EDGES = (0., .002, .01, .03, .1, .3, 1.01)


def load(path):
    op = gzip.open if path.endswith('.gz') else open
    with op(path, 'rt') as h:
        return json.load(h)


def hit(frame, us_white):
    """Squares of the enemy men that attack our king on this frame's board."""
    b = to_board(frame['board'], not us_white)
    k = b.king(chess.WHITE if us_white else chess.BLACK)
    if k is None:
        return []
    return list(b.attackers(chess.BLACK if us_white else chess.WHITE, k))


def main():
    runs = [a for a in sys.argv[1:] if os.path.isdir(a)]
    arms = None
    for i, a in enumerate(sys.argv):
        if a == '--arms':
            arms = set(sys.argv[i + 1].split(','))
    B = collections.defaultdict(collections.Counter)
    H = collections.Counter()
    total = collections.Counter()
    for run in runs:
        for name in sorted(os.listdir(run + '/games')):
            stem = name.split('.json')[0]
            arm, pair, colour = stem.rsplit('-', 2)
            if arms and arm not in arms:
                continue
            path = f'{run}/metrics/{stem}.candidate.jsonl'
            if not os.path.exists(path):
                continue
            frames = load(f'{run}/games/{name}')['frames']
            white = colour == 'white'
            view = colour
            stated = []
            for line in open(path):
                d = json.loads(line)
                if 'move' in d and 'seq' in d:
                    stated.append(d)
            # our j-th move is the move into frame 2j+1 as White, 2j+2 as Black
            total['games'] += 1
            for d in stated:
                j = d['seq']
                for base in (1, 0):
                    i = 2 * (j - base) + (1 if white else 2)
                    if 0 < i < len(frames) and (frames[i].get('move') or '')[:4] == d['move'][:4]:
                        break
                else:
                    total['unmatched'] += 1
                    continue
                if 'kingRiskUsed' not in d:
                    total['no check'] += 1
                    continue
                p = d['kingRiskUsed']
                lost = bool(hit(frames[i], white))
                b = next(k for k in range(len(EDGES) - 1) if EDGES[k] <= p < EDGES[k + 1])
                c = B[b]
                c['n'] += 1
                c['p'] += p
                c['lost'] += lost
                total['n'] += 1
                total['p'] += p
                total['lost'] += lost
                before = hit(frames[i - 1], white)
                seen = frames[i - 1].get(view) or ''
                if before and seen and all(seen[s] == '?' for s in before):
                    H['n'] += 1
                    H['left'] += lost
                    H['p'] += p
                    if lost:
                        H['p left'] += p
                        H['low'] += p < .05
                        H['mid'] += .05 <= p < .25
    print(' '.join(runs), dict(total))
    print('  stated chance    moves   mean stated   came true   lost')
    for k in range(len(EDGES) - 1):
        c = B[k]
        if c['n']:
            print(f"  {EDGES[k]:5.3f}-{EDGES[k + 1]:5.3f} {c['n']:8d}   {100 * c['p'] / c['n']:9.3f}%  {100 * c['lost'] / c['n']:9.3f}%   {c['lost']}")
    if total['n']:
        print(f"  stated in all {total['p']:.1f} king losses, happened {total['lost']} ({total['lost'] / max(1e-9, total['p']):.2f} times)")
    if H['n']:
        print(f"  turns under an unseen attack: {H['n']} ({H['n'] / total['games']:.2f} a game), left standing {H['left']} ({100 * H['left'] / H['n']:.0f}%); stated for those left {100 * H['p left'] / max(1, H['left']):.0f}%; "
              f"stated under 5% in {H['low']}, 5 to 25% in {H['mid']}")


if __name__ == '__main__':
    main()

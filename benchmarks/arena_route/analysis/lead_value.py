#!/usr/bin/env python3
"""What is a material lead worth between the two bots of a study, and which scale fits the search's
value mapping tanh(centipawns / scale)?

  python lead_value.py RUN [RUN ...]

From each saved game: the candidate's material lead in pawns at plies 20 to 80 (games that
went on at least ten more plies) against its points. Prints points by lead and the scale that best
fits points = (1 + tanh(100 * lead / scale)) / 2. The search uses 600.
"""
import collections
import glob
import gzip
import json
import math
import sys

VALUE = {'p': 1, 'n': 3, 'b': 3, 'r': 5, 'q': 9}
PLIES = (20, 30, 40, 50, 60, 80)


def main():
    samples = []
    games = 0
    for run in sys.argv[1:]:
        rows = {(r['arm'], r['pair'], r['color']): r for r in map(json.loads, open(f'{run}/rows.jsonl')) if not r.get('infra')}
        for (arm, pair, color), row in rows.items():
            paths = glob.glob(f'{run}/games/{arm}-{pair:03d}-{color}.json.gz')
            if not paths:
                continue
            game = json.load(gzip.open(paths[0], 'rt'))
            frames = game.get('frames') or []
            sign = 1 if color == 'white' else -1
            games += 1
            for ply in PLIES:
                if len(frames) > ply + 10:
                    lead = sum(VALUE.get(c.lower(), 0) * (1 if c.isupper() else -1) for c in frames[ply]['board']) * sign
                    samples.append((ply, lead, row['points']))
    print(f'{games} games, {len(samples)} samples')
    by = collections.defaultdict(lambda: [0, 0.])
    for ply, lead, points in samples:
        key = (ply, max(-6, min(6, lead)))
        by[key][0] += 1
        by[key][1] += points
    for ply in PLIES:
        print(f'  ply {ply}: ' + '  '.join(f'{lead:+d}: {100 * by[(ply, lead)][1] / by[(ply, lead)][0]:.0f}% (n={by[(ply, lead)][0]})'
                                           for lead in range(-6, 7) if by[(ply, lead)][0] >= 15))
    for label, chosen in (('ply 20', (20,)), ('ply 30', (30,)), ('ply 40', (40,)), ('ply 50', (50,)), ('ply 60', (60,)), ('ply 80', (80,)), ('plies 20-40', (20, 30, 40)), ('plies 60-80', (60, 80)), ('all', PLIES)):
        sub = [(lead, points) for ply, lead, points in samples if ply in chosen]
        if not sub:
            continue

        def fit(scale):
            total = 0.
            for lead, points in sub:
                q = min(1 - 1e-6, max(1e-6, (1 + math.tanh(100 * lead / scale)) / 2))
                total += points * math.log(q) + (1 - points) * math.log(1 - q)
            return total
        best = max(range(300, 6001, 100), key=fit)
        print(f'  {label}: {len(sub)} samples, best scale {best} (log-likelihood {fit(best):.0f}; at 600 {fit(600):.0f}; at 1200 {fit(1200):.0f})')


if __name__ == '__main__':
    main()

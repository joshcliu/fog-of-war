#!/usr/bin/env python3
"""First moves by colour and arm from a run's finished games (frames), with shares.

  python first_moves.py RUN [N_PLIES_EACH]

White: our first move; Black: our first reply with the opponent's first move. Reads saved files only.
"""
import collections
import gzip
import json
import os
import sys


def main():
    run = sys.argv[1]
    d = os.path.join(run, 'games')
    first = collections.defaultdict(collections.Counter)
    n = collections.Counter()
    for f in sorted(os.listdir(d)):
        if not f.endswith('.json.gz'):
            continue
        arm, _, colour = f[:-len('.json.gz')].rsplit('-', 2)
        try:
            g = json.load(gzip.open(os.path.join(d, f), 'rt'))
        except (OSError, ValueError):
            continue
        moves = [x['move'] for x in g.get('frames', []) if x.get('move')]
        if len(moves) < 4:
            continue
        key = (arm, colour)
        n[key] += 1
        if colour == 'white':
            first[key][moves[0]] += 1
            first[(arm, 'white 2nd')][moves[0] + ' ' + moves[1] + ' ' + moves[2]] += 1
            n[(arm, 'white 2nd')] += 1
        else:
            first[key][moves[0] + ' ' + moves[1]] += 1
    for key in sorted(first):
        top = ', '.join(f"{m} {100 * c / n[key]:.0f}%" for m, c in first[key].most_common(5))
        print(f"  {key[0]:6s} {key[1]:10s} {n[key]:4d} | {top}")


if __name__ == '__main__':
    main()

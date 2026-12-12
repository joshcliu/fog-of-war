#!/usr/bin/env python3
"""Would a book keyed on what the mover sees predict opening moves better than the feature table?

For each move of the saved arena games the key is the mover's own view before moving. Counts of the
move played under each key are taken from six games in seven and scored on the seventh, per band of
the mover's move number: nats per move above an even spread over the legal moves, for a book pooled
over all bots (smoothed towards even), next to how often a held-out view was in the book at all.

  python book_probe.py GAMES.jsonl.gz PREFIX      (PREFIX.pos from extract.cpp gives the legal-move counts)
"""
import collections
import gzip
import json
import math
import sys

import numpy as np


def main():
    games, prefix = sys.argv[1], sys.argv[2]
    pos = np.fromfile(prefix + '.pos', dtype=np.int32).reshape(-1, 4)
    legal = dict(zip(pos[:, 0].tolist(), pos[:, 1].tolist()))
    book = collections.defaultdict(collections.Counter)
    held = []
    line_number = 0
    with gzip.open(games, 'rt') as handle:
        for number, line in enumerate(handle):
            game = json.loads(line)
            for ply, move in enumerate(game['moves']):
                side = 'white' if ply % 2 == 0 else 'black'
                own = ply // 2 + 1
                if own <= 20:
                    key = (side, game['frames'][ply][side])
                    if number % 7 == 0:
                        held.append((own, key, move, legal.get(line_number, 0), game['players'][side]['name']))
                    else:
                        book[key][move] += 1
                line_number += 1
    print(f'{len(book)} views in the book; {len(held)} held-out moves')
    bands = ((1, 2), (3, 4), (5, 6), (7, 8), (9, 10), (11, 14), (15, 20))
    for alpha in (1., 4.):
        print(f'pooled book, {alpha:g} pseudo-moves spread evenly:')
        for low, high in bands:
            gains, seen, sharp = [], 0, []
            for own, key, move, n, _ in held:
                if not (low <= own <= high) or n < 2:
                    continue
                counts = book.get(key)
                total = sum(counts.values()) if counts else 0
                seen += total > 0
                p = ((counts[move] if counts else 0) + alpha / n) / (total + alpha)
                gains.append(math.log(p) + math.log(n))
                if total >= 20:
                    sharp.append(math.log(p) + math.log(n))
            print(f"  mover's move {low:2d}-{high:2d}: n={len(gains):6d}  view in book {100 * seen / len(gains):5.1f}%  gain over even {np.mean(gains):+.3f} nats ({math.exp(np.mean(gains)):.2f}x)"
                  f"   where the view was seen 20+ times: {np.mean(sharp) if sharp else float('nan'):+.3f} (n={len(sharp)})")


if __name__ == '__main__':
    main()

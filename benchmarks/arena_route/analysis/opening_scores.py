#!/usr/bin/env python3
"""Score by the first own moves, from saved study games (both sides are builds of ours).

  python opening_scores.py DEPTH MIN_GAMES RUN [RUN...]

For every saved game: White's first DEPTH moves and Black's first DEPTH moves, with the result. Printed: White's
score by White's line, Black's score by Black's line (lines with MIN_GAMES games or more, with a 95% interval
from the normal approximation), and for DEPTH 1 the table of White's score by both first moves. Both players are
near-equal builds, so a line's score says how the line does between such bots, not how a build does.
"""
import glob
import gzip
import json
import sys
from collections import defaultdict


def main():
    depth, least = int(sys.argv[1]), int(sys.argv[2])
    white, black, both = defaultdict(list), defaultdict(list), defaultdict(list)
    games = 0
    for run in sys.argv[3:]:
        for path in glob.glob(f'{run}/games/*.json.gz'):
            try:
                game = json.load(gzip.open(path, 'rt'))
            except Exception:
                continue
            moves = [f['move'] for f in game['frames'][1:]]
            result = game.get('result')
            if result not in ('1-0', '0-1', '1/2-1/2') or len(moves) < 2 * depth:
                continue
            score = {'1-0': 1., '0-1': 0., '1/2-1/2': .5}[result]
            games += 1
            w, b = ' '.join(moves[0:2 * depth:2]), ' '.join(moves[1:2 * depth:2])
            white[w].append(score)
            black[b].append(1. - score)
            both[(w, b)].append(score)
    print(games, 'games')
    for label, table in (('White line', white), ('Black line', black)):
        total = sum(len(v) for v in table.values())
        mean = sum(sum(v) for v in table.values()) / total
        print(f'\n{label}: overall {100 * mean:.1f}% over {total}')
        for line, v in sorted(table.items(), key=lambda kv: -len(kv[1])):
            if len(v) < least:
                continue
            n, m = len(v), sum(v) / len(v)
            sd = (sum((x - m) ** 2 for x in v) / max(1, n - 1)) ** .5
            print(f'  {line:28s} n={n:5d} share={100 * n / total:5.1f}%  score={100 * m:5.1f}%  +/-{196 * sd / n ** .5:4.1f}')
    if depth == 1:
        ws = [w for w, v in sorted(white.items(), key=lambda kv: -len(kv[1])) if len(v) >= least]
        bs = [b for b, v in sorted(black.items(), key=lambda kv: -len(kv[1])) if len(v) >= least]
        print('\nWhite score (games) by first moves; rows White, columns Black')
        print(' ' * 8 + ''.join(f'{b:>14s}' for b in bs))
        for w in ws:
            cells = []
            for b in bs:
                v = both.get((w, b), [])
                cells.append(f'{100 * sum(v) / len(v):6.1f}% ({len(v):3d})' if v else ' ' * 13)
            print(f'{w:8s}' + ''.join(f'{c:>14s}' for c in cells))


if __name__ == '__main__':
    main()

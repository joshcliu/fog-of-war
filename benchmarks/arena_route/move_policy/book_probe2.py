#!/usr/bin/env python3
"""Opening book keyed on the mover's view, mixed with the feature table: how much does it add, and
does it hold for a bot whose games are left out of the book?

  python book_probe2.py GAMES.jsonl.gz PREFIX TABLE.bin

For held-out games (every seventh): the played move's probability under the table alone, and under
cap * book + (1 - cap) * table where the book's share grows with how often the view was seen
(count / (count + 4), at most `cap`). "others' book" removes the mover's own bot from the counts.
Reported in nats per move above an even spread over the legal moves.
"""
import collections
import gzip
import json
import math
import sys

import numpy as np

SLOTS = 11


def main():
    games, prefix, table_path = sys.argv[1:4]
    pos = np.fromfile(prefix + '.pos', dtype=np.int32).reshape(-1, 4)
    cand = np.fromfile(prefix + '.cand', dtype=np.int32).reshape(-1, SLOTS + 1)
    table = np.fromfile(table_path, dtype=np.float32)
    start = np.concatenate([[0], np.cumsum(pos[:, 1].astype(np.int64))[:-1]])
    row_of = {int(line): i for i, line in enumerate(pos[:, 0])}
    book = collections.defaultdict(lambda: collections.defaultdict(collections.Counter))   # key -> bot -> move counts
    held = []
    line_number = 0
    with gzip.open(games, 'rt') as handle:
        for number, line in enumerate(handle):
            game = json.loads(line)
            for ply, move in enumerate(game['moves']):
                side = 'white' if ply % 2 == 0 else 'black'
                own = ply // 2 + 1
                if own <= 14:
                    key = (side, game['frames'][ply][side])
                    bot = game['players'][side]['name']
                    if number % 7 == 0:
                        held.append((own, key, move, line_number, bot))
                    else:
                        book[key][bot][move] += 1
                line_number += 1
    bands = ((1, 2), (3, 4), (5, 6), (7, 8), (9, 10), (11, 14))
    for cap in (.8, .95):
        print(f'book share at most {cap}:')
        for low, high in bands:
            base, mixed, others = [], [], []
            for own, key, move, line, bot in held:
                if not (low <= own <= high) or line not in row_of:
                    continue
                i = row_of[line]
                n, played = int(pos[i, 1]), int(pos[i, 2])
                z = table[cand[start[i]:start[i] + n, :SLOTS]].sum(1)
                z -= z.max()
                p = np.exp(z)
                p_table = float(p[played] / p.sum())
                entry = book.get(key)
                total_all = sum(sum(c.values()) for c in entry.values()) if entry else 0
                count_all = sum(c[move] for c in entry.values()) if entry else 0
                own_counts = entry.get(bot) if entry else None
                total_other = total_all - (sum(own_counts.values()) if own_counts else 0)
                count_other = count_all - (own_counts[move] if own_counts else 0)

                def blend(count, total):
                    if not total:
                        return p_table
                    share = min(cap, total / (total + 4.))
                    return share * count / total + (1 - share) * p_table
                base.append(math.log(p_table) + math.log(n))
                mixed.append(math.log(blend(count_all, total_all)) + math.log(n))
                others.append(math.log(blend(count_other, total_other)) + math.log(n))
            print(f"  mover's move {low:2d}-{high:2d}: n={len(base):6d}  table {np.mean(base):+.3f}  with book {np.mean(mixed):+.3f}  with others' book {np.mean(others):+.3f} nats over even")


if __name__ == '__main__':
    main()

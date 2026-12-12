#!/usr/bin/env python3
"""Where each opening line went: games of a `lines_report.py --games` listing grouped by their first moves.

  python lines_groups.py LISTING.txt [LINE:PLIES ...]        default e:8 q:9 a3:6 b:9 a4:7 d:6

Per group: games, games the candidate won at once (king capture within 16 plies), the other games and their score.
"""
import collections
import re
import sys

rows = [l for l in open(sys.argv[1]) if re.match(r'^[A-Z0-9]+ +\d+ +(white|black)', l)]
specs = sys.argv[2:] or ['e:8', 'q:9', 'a3:6', 'b:9', 'a4:7', 'd:6']
for spec in specs:
    line, _, plies = spec.partition(':')
    chosen = [l for l in rows if f'line {line} ' in l]
    groups = collections.defaultdict(list)
    for l in chosen:
        field = l.split()
        points, length = float(field[3]), int(field[4])
        groups[' '.join(l.split('|')[1].split()[:int(plies)])].append((points, length <= 16 and 'King capturable' in l))
    print(f'== line {line}: {len(chosen)} games')
    for key, games in sorted(groups.items(), key=lambda kv: -len(kv[1])):
        rest = [p for p, short in games if not short]
        won = sum(short and p == 1 for p, short in games)
        print(f'  {len(games):3d}  at once {won:2d}  others {len(rest):2d} scoring {100 * sum(rest) / len(rest) if rest else 0:5.1f}%  | {key}')

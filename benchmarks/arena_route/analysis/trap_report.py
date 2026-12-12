#!/usr/bin/env python3
"""Per line of a trap replay: how often the bot parried, and what it played.

  python trap_report.py OUT_DIR [OUT_DIR...]
"""
import collections
import json
import sys

for out in sys.argv[1:]:
    lines = collections.defaultdict(list)
    for text in open(f'{out}/rows.jsonl'):
        row = json.loads(text)
        lines[row['id'].rsplit('-', 1)[0].split('-', 1)[1]].append(row)
    print(out)
    for name, rows in lines.items():
        good = [r for r in rows if not r.get('error')]
        moves = collections.Counter(r['choice'] + ('' if r['safe'] else '!') for r in good)
        risk = [r['metrics'].get('kingRiskWhole') for r in good if r.get('metrics')]
        roots = [r['metrics'].get('rootWorlds') for r in good if r.get('metrics')]
        boards = [r['metrics'].get('positions') for r in good if r.get('metrics')]
        print(f'  {name:42s} parried {sum(r["safe"] for r in good):2d} of {len(good):2d}  errors {len(rows) - len(good)}  '
              f'belief {min(boards) if boards else "-"}-{max(boards) if boards else "-"} roots {max(roots) if roots else "-"}  moves: '
              + ' '.join(f'{m}x{n}' for m, n in moves.most_common()))

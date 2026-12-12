#!/usr/bin/env python3
"""Trap replays side by side: per line and build, the moves chosen and how many leave the king safe.

  python trap_replay_report.py DIR NAME [NAME ...]        (DIR/NAME/rows.jsonl from replay.py; DIR/cases.jsonl)
"""
import collections
import json
import os
import sys

folder, names = sys.argv[1], sys.argv[2:]
lines = {}
for text in open(os.path.join(folder, 'cases.jsonl')):
    case = json.loads(text)
    lines[case['id']] = case['line']
for line in dict.fromkeys(lines.values()):
    print(line)
    for name in names:
        path = os.path.join(folder, name, 'rows.jsonl')
        rows = [json.loads(x) for x in open(path)] if os.path.exists(path) else []
        rows = [r for r in rows if lines.get(r['id']) == line and r.get('error') is None]
        moves = collections.Counter(r['choice'] for r in rows)
        safe = sum(bool(r.get('safe')) for r in rows)
        risk = [r['metrics'].get('kingRiskWhole', 0) for r in rows if r.get('metrics')]
        trap = [r['metrics'].get('kingTrap') for r in rows if r.get('metrics') and r['metrics'].get('kingTrap') is not None]
        swaps = sum(bool(r['metrics'].get('kingOverride')) for r in rows if r.get('metrics'))
        text = ', '.join(f'{m} x{c}' for m, c in moves.most_common())
        extra = f', exposure of the searched move {sum(trap) / len(trap):.2f}' if trap else ''
        print(f'  {name:5s} safe {safe} of {len(rows)}; king check replaced {swaps}; risk of the searched move {100 * sum(risk) / max(1, len(risk)):.1f}%{extra}; {text}')

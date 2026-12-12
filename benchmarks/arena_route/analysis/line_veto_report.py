#!/usr/bin/env python3
"""What the line veto did: per game of a run, the scripted moves with the worker's reading and any veto.

  python line_veto_report.py RUN [--all]

Reads RUN/metrics/*.jsonl (the candidate's per-move log). Per game: the line, each of our first six moves with its
source, lineRisk and lineRiskLeast when a proposal was read, and the move vetoed if any. Then totals: proposals
read, played, vetoed, played without a reading. --all also prints games without a proposal.
"""
import glob
import json
import os
import sys

run = sys.argv[1]
totals = dict(read=0, played=0, vetoed=0, unread=0, games=0, vetoGames=0)
for path in sorted(glob.glob(os.path.join(run, 'metrics', '*'))):
    rows = []
    for line in open(path):
        try:
            rows.append(json.loads(line))
        except ValueError:
            pass
    rows = [r for r in rows if 'move' in r and 'decision' in r]
    if not rows:
        continue
    totals['games'] += 1
    line_name = next((r['openingLine'] for r in rows if 'openingLine' in r), '-')
    parts, vetoed = [], False
    for r in rows[:6]:
        tag = r['move']
        if 'lineRisk' in r:
            totals['read'] += 1
            tag += f"[{r['lineRisk']:.4f}/{r.get('lineRiskLeast', 0):.4f}]"
        if r.get('lineVetoed'):
            totals['vetoed'] += 1
            vetoed = True
            tag += f"(vetoed {r['lineVetoed']})"
        elif r.get('decisionSource') == 'line':
            totals['played'] += 1
            if 'lineRisk' not in r:
                totals['unread'] += 1
                tag += '(unread)'
            tag += '*'
        parts.append(tag)
    totals['vetoGames'] += vetoed
    if vetoed or '--all' in sys.argv:
        print(f"{os.path.basename(path)[:44]:44s} line {line_name:3s} | {' '.join(parts)}")
print(totals)

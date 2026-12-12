#!/usr/bin/env python3
"""Where the deep check ran in a game study and what it did.

  python deep_games.py RUN [ARM]

Reads the candidate's per-turn metrics (RUN/metrics/ARM-*.candidate.jsonl) and RUN/rows.jsonl. Per band of
own turns: turns, share with the deep check run, share where it replaced the search's move, mean seconds
when run, median belief size. Then the arm's score by how many moves the deep check replaced in a game.
"""
import collections
import glob
import json
import os
import sys

run = sys.argv[1]
arm = sys.argv[2] if len(sys.argv) > 2 else 'DE'
points = {}
for line in open(f'{run}/rows.jsonl'):
    r = json.loads(line)
    if r['arm'] == arm:
        points[(r['pair'], r['color'])] = r['points']
bands = [(1, 6), (7, 12), (13, 20), (21, 30), (31, 45), (46, 999)]
stat = {b: collections.defaultdict(float) for b in bands}
sizes = {b: [] for b in bands}
per_game = {}
for path in sorted(glob.glob(f'{run}/metrics/{arm}-*.candidate.jsonl')):
    name = os.path.basename(path).split('.')[0]
    _, pair, color = name.rsplit('-', 2)
    key = (int(pair), color)
    turn = 0
    replaced = late = ran = 0
    for line in open(path):
        try:
            m = json.loads(line)
        except ValueError:
            continue
        if 'choice' not in m:
            continue
        turn += 1
        b = next(x for x in bands if x[0] <= turn <= x[1])
        s = stat[b]
        s['turns'] += 1
        sizes[b].append(m.get('positions') or 0)
        s['small'] += (m.get('positions') or 0) <= 256
        if 'deepSeconds' in m:
            s['ran'] += 1; ran += 1
            s['seconds'] += m['deepSeconds']
            if m.get('deepOverride'):
                s['replaced'] += 1; replaced += 1
                late += turn > 12
            s['veto'] += bool(m.get('deepVeto'))
    per_game[key] = (ran, replaced, late)
print(f'{run} arm {arm}: {len(per_game)} games with metrics')
print('  own turns   turns  belief<=256  deep ran  replaced (of ran)  seconds when run  median belief')
for b in bands:
    s = stat[b]
    if not s['turns']:
        continue
    q = sorted(sizes[b])
    print(f"  {b[0]:3d}-{b[1]:<4d}  {int(s['turns']):6d}  {100 * s['small'] / s['turns']:9.1f}%  {100 * s['ran'] / s['turns']:7.1f}%  {100 * s['replaced'] / max(1, s['ran']):8.1f}%          "
          f"{s['seconds'] / max(1, s['ran']):6.2f}          {q[len(q) // 2]}")
tot = [0, 0, 0]
for v in per_game.values():
    for i in range(3):
        tot[i] += v[i]
n = len(per_game)
print(f'  a game: deep check ran {tot[0] / n:.1f} times, replaced {tot[1] / n:.1f} moves, {tot[2] / n:.1f} of them after own turn 12')
groups = collections.defaultdict(list)
for key, (ran, replaced, late) in per_game.items():
    if key in points:
        groups['0' if late == 0 else '1-2' if late <= 2 else '3-5' if late <= 5 else '6+'].append(points[key])
for g in ('0', '1-2', '3-5', '6+'):
    if groups[g]:
        print(f'  games with {g:3s} moves replaced after turn 12: {len(groups[g]):3d}, score {100 * sum(groups[g]) / len(groups[g]):.1f}%')

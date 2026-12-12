#!/usr/bin/env python3
"""Walk-in cases: how often each build's reply leaves its king capturable, on the cases all builds have replayed.

  python walkin_report.py DIR NAME [NAME ...]        (DIR/NAME/rows.jsonl from replay.py)
"""
import json, os, sys
folder, names = sys.argv[1], sys.argv[2:]
rows = {}
for name in names:
    path = f'{folder}/{name}/rows.jsonl'
    rows[name] = {json.loads(l)['id']: json.loads(l) for l in open(path)} if os.path.exists(path) else {}
shared = set.intersection(*[set(r) for r in rows.values()]) if rows else set()
shared = {i for i in shared if all(rows[n][i].get('error') is None for n in names)}
print(f'{len(shared)} cases replayed by all of {", ".join(names)}')
for name in names:
    mine = [rows[name][i] for i in sorted(shared)]
    done = len(rows[name])
    unsafe = sum(not r['safe'] for r in mine)
    same = sum(r['choice'] == r.get('recordedMove', '') for r in mine)
    over = sum(bool(r['metrics'].get('kingOverride')) for r in mine)
    risk = sum(r['metrics'].get('kingRiskWhole', 0) for r in mine) / max(len(mine), 1)
    print(f'   {name:8s} unsafe {unsafe:3d} of {len(mine)} = {unsafe / max(len(mine), 1):5.1%}; king check replaced the move in {over}; mean chance it gave its own move {risk:.3f}; replayed so far {done}')
if len(names) > 1 and shared:
    base = names[0]
    for name in names[1:]:
        fixed = sum((not rows[base][i]['safe']) and rows[name][i]['safe'] for i in shared)
        broke = sum(rows[base][i]['safe'] and not rows[name][i]['safe'] for i in shared)
        print(f'   {name} against {base}: safe where {base} was unsafe {fixed}, unsafe where {base} was safe {broke}')

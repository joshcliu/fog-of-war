#!/usr/bin/env python3
"""Per arm of an attack replay: how often the bot played a move that attacks the enemy king unseen.

  python attack_report.py CASES.jsonl.gz LABEL=OUT_DIR [LABEL=OUT_DIR...]

Cases are those of attack_cases.py (`safe` = the attacking moves). Rows of the arms are compared on the cases
both finished. Also the search's own numbers at the decision (iterations, expansions, model nodes).
"""
import gzip
import json
import sys


def mean(values):
    values = [v for v in values if isinstance(v, (int, float))]
    return sum(values) / len(values) if values else float('nan')


cases = {}
for text in gzip.open(sys.argv[1], 'rt'):
    case = json.loads(text)
    cases[case['id']] = case
arms = {}
for spec in sys.argv[2:]:
    label, _, out = spec.partition('=')
    rows = {}
    for text in open(f'{out}/rows.jsonl'):
        row = json.loads(text)
        if not row.get('error'):
            rows[row['id']] = row
    arms[label] = rows
shared = set(cases)
for rows in arms.values():
    shared &= set(rows)
print(f'{len(cases)} cases, {len(shared)} finished in every arm; the game itself played an attack in {sum(cases[i]["played"] for i in shared)}')
print('arm        done  attacks (share)  on shared  same move as game  iterations  expansions  modelNodes  attackNodes  search s')
for label, rows in arms.items():
    hit = sum(r['safe'] for r in rows.values())
    hit_shared = sum(rows[i]['safe'] for i in shared)
    same = sum(rows[i]['choice'] == cases[i]['recordedMove'] for i in shared)
    m = [r.get('metrics') or {} for r in rows.values()]
    print(f'{label:10s} {len(rows):4d}  {hit:3d} ({100 * hit / max(1, len(rows)):4.1f}%)   {hit_shared:3d}/{len(shared):3d}   {same:3d}/{len(shared):3d}        '
          f'{mean([x.get("iterations") for x in m]):8.1f}  {mean([x.get("expansions") for x in m]):9.0f}  {mean([x.get("modelNodes") for x in m]):9.0f}  '
          f'{mean([x.get("modelAttackNodes") for x in m]):9.0f}  {mean([x.get("searchSeconds") for x in m]):6.2f}')
labels = list(arms)
if len(labels) >= 2:
    a, b = labels[0], labels[1]
    only_a = sum(arms[a][i]['safe'] and not arms[b][i]['safe'] for i in shared)
    only_b = sum(arms[b][i]['safe'] and not arms[a][i]['safe'] for i in shared)
    both = sum(arms[a][i]['safe'] and arms[b][i]['safe'] for i in shared)
    print(f'on shared cases: both attacked {both}, only {a} {only_a}, only {b} {only_b}')

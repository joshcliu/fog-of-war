#!/usr/bin/env python3
"""Does the worker's deep check choose what the reader's rule chooses from the same table?

  python deep_match.py RUN [EVEN] [GAP]

Per row with a dumped table: the move the row played, the move rule flat EVEN GAP picks from the table, and
where they differ the means of both under the rule, the belief's size, the boards in the table and the time.
"""
import json
import sys
sys.path.insert(0, 'src')
from deep_rules import parse, means  # noqa: E402

run = sys.argv[1]
even = float(sys.argv[2]) if len(sys.argv) > 2 else .25
gap = float(sys.argv[3]) if len(sys.argv) > 3 else .03
n = same = no_table = 0
kinds = {}
for line in open(f'{run}/rows.jsonl'):
    r = json.loads(line)
    if r.get('error') or r.get('source') != 'search' or not r.get('choice'):
        continue
    m = r['metrics']
    if 'deepTable' not in m:
        no_table += 1
        print(f"  no table  {r['id']:28s} boards {m.get('positions')}  deepBoards {m.get('deepBoards')}  keys {sorted(k for k in m if k.startswith('deep'))}")
        continue
    moves, search, table = parse(m)
    if not table:
        no_table += 1
        print(f"  empty table {r['id']:28s} boards {m.get('positions')} deepBoards {m.get('deepBoards')} jobs {m.get('deepJobs')} seconds {m.get('deepSeconds')}")
        continue
    k = len(moves)
    mu = means(table, k, even)
    best = max(range(k), key=lambda a: mu[a])
    pick = moves[best] if mu[best] >= mu[0] + gap else moves[0]
    n += 1
    if pick == r['choice']:
        same += 1
        continue
    played = moves.index(r['choice']) if r['choice'] in moves else -1
    kind = 'played the search move' if r['choice'] == moves[0] else 'played another candidate' if played >= 0 else 'played a move outside the table'
    kinds[kind] = kinds.get(kind, 0) + 1
    print(f"  differ  {r['id']:28s} boards {m.get('positions')} in table {len(table)} of {m.get('deepBoards')}  {m.get('deepSeconds', 0):.2f}s  "
          f"search {moves[0]} {mu[0]:+.3f}  rule {pick} {mu[best]:+.3f}  played {r['choice']} {mu[played] if played >= 0 else float('nan'):+.3f}  "
          f"override {m.get('deepOverride')} veto {[(k2, m[k2]) for k2 in m if k2.startswith('deep') and k2 not in ('deepTable', 'deepMoves', 'deepSearch')]}")
print(f'{run}: {n} rows with a table, the rule and the worker agree on {same}; without a table {no_table}; {kinds}')

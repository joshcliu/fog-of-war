"""King-attack replays by material balance of the defender: where do unsafe answers cost games not already lost?

  python unsafe_material.py CASES.jsonl.gz RUN [RUN ...]
"""
import gzip, json, sys, collections
with gzip.open(sys.argv[1], 'rt') as h:
    cases = {c['id']: c for c in map(json.loads, h)}
BANDS = (('behind 3+', -99, -3), ('within 2', -2, 2), ('ahead 3+', 3, 99))
for run in sys.argv[2:]:
    rows = [r for r in map(json.loads, open(f'{run}/rows.jsonl')) if not r.get('error')]
    print(f'{run}: {len(rows)} cases')
    for name, low, high in BANDS:
        sub = [r for r in rows if low <= cases[r['id']]['materialBalance'] <= high]
        if not sub: continue
        unsafe = [r for r in sub if not r['safe']]
        rec = sum(bool(cases[r['id']]['recordedLost']) for r in sub)
        m = [r['metrics'] for r in unsafe if r.get('metrics') and 'kingRiskWhole' in r['metrics']]
        safer = sum(x['kingRiskWhole'] - x.get('kingRiskLeast', 0) >= .02 for x in m)
        legal = sum(len(cases[r['id']]['safe']) / max(1, cases[r['id']]['legal']) for r in sub) / len(sub)
        print(f'  {name:10s} cases {len(sub):3d}  unsafe {len(unsafe):3d} ({100 * len(unsafe) / len(sub):4.1f}%)  the bot in the game: {100 * rec / len(sub):4.1f}%   '
              f'share of legal moves that are safe {100 * legal:4.1f}%   unsafe with a move the belief rated 2+ points safer: {safer}')

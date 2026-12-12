"""King-attack replay rows: what the bot's own belief said about the moves it answered unsafely with.

  python unsafe_anatomy.py RUN [RUN ...]
"""
import json, sys, collections
def q(v, p): v = sorted(v); return v[min(len(v) - 1, int(p * len(v)))] if v else float('nan')
for run in sys.argv[1:]:
    rows = [json.loads(l) for l in open(f'{run}/rows.jsonl')]
    rows = [r for r in rows if not r.get('error')]
    print(f'{run}: {len(rows)} cases, unsafe {sum(not r["safe"] for r in rows)}; by set', {s: f'{sum(not r["safe"] for r in rows if r["set"] == s)}/{sum(r["set"] == s for r in rows)}' for s in sorted({r["set"] for r in rows})})
    print('  source', collections.Counter((r['source'], r['safe']) for r in rows))
    for label, sub in (('unsafe', [r for r in rows if not r['safe']]), ('safe', [r for r in rows if r['safe']])):
        m = [r['metrics'] for r in sub if r.get('metrics') and 'kingRiskWhole' in r['metrics']]
        if not m: continue
        whole = [x['kingRiskWhole'] for x in m]; least = [x.get('kingRiskLeast', 0) for x in m]; prior = [x.get('silentPrior', 0) for x in m]
        bands = collections.Counter('0' if w <= 0 else 'under 2%' if w < .02 else '2-10%' if w < .1 else '10-30%' if w < .3 else '30%+' for w in whole)
        print(f'  {label:6s} n {len(m):3d}  belief chance the chosen move loses the king: {dict(bands)}  median {q(whole, .5):.3f}')
        print(f'         least-risk move: zero {sum(l <= 0 for l in least)}, under 2% {sum(0 < l < .02 for l in least)}, more {sum(l >= .02 for l in least)};'
              f' weight on boards with our king attacked unseen: median {q(prior, .5):.2f}, under 5%: {sum(p < .05 for p in prior)}; overrides {sum(bool(x.get("kingOverride")) for x in m)};'
              f' empty belief {sum(bool(x.get("empty")) for x in m)}; boards median {q([x.get("rootWorlds", 0) for x in m], .5)}')
        gap = [x['kingRiskWhole'] - x.get('kingRiskLeast', 0) for x in m]
        print(f'         chosen minus least risk: zero {sum(g <= 1e-9 for g in gap)}, under 2% {sum(1e-9 < g < .02 for g in gap)}, 2-10% {sum(.02 <= g < .1 for g in gap)}, 10%+ {sum(g >= .1 for g in gap)}')

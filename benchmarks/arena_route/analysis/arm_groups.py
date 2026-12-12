import json, sys
rows = [json.loads(l) for l in open(sys.argv[1])]
def q(v, p): v = sorted(v); return v[min(len(v) - 1, int(p * len(v)))]
GROUPS = (('T on, K off', lambda a: a[3] == 'T' and a[4] == 'k'), ('T off, K off', lambda a: a[3] == 't' and a[4] == 'k'),
          ('A on, T on, K off', lambda a: a[1] == 'A' and a[3] == 'T' and a[4] == 'k'),
          ('W, V, K off (v10 base; A and T either way)', lambda a: a[0] == 'w' and a[2] == 'v' and a[4] == 'k'), ('W off, V off', lambda a: a[0] == 'w' and a[2] == 'v'),
          ('A on, V off', lambda a: a[1] == 'A' and a[2] == 'v'), ('A off, V off', lambda a: a[1] == 'a' and a[2] == 'v'))
for label, pick in GROUPS:
    sub = [r for r in rows if pick(r['arm'])]
    c = [r['candidateClock'] for r in sub]
    score = 100 * sum(r['points'] for r in sub) / len(sub)
    print(f'{label}: games {len(sub)}, score {score:.1f}%, final clock min {min(c):.1f}, 1% {q(c, .01):.1f}, 5% {q(c, .05):.1f}, median {q(c, .5):.1f}; peak MiB max {max(r["candidatePeakRssMiB"] for r in sub)}; draws {sum(r["points"] == .5 for r in sub)}')

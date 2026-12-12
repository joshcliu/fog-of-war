"""pool_pairs.py REF ARM RUN[=NAME] [RUN[=NAME] ...]: ARM minus REF over the seed pairs of several runs, pooled.

Paired bootstrap over seed pairs. RUN=NAME reads the arm called NAME in that run as ARM (the same settings under
another arm name, for instance set by a package's defaults in one run and by environment in another).
"""
import sys, json, random
ref, arm, runs = sys.argv[1], sys.argv[2], sys.argv[3:]
diffs = []
for spec in runs:
    run, _, name = spec.partition('=')
    name = name or arm
    by = {}
    for line in open(run + '/rows.jsonl'):
        r = json.loads(line)
        by.setdefault(r['pair'], {}).setdefault(r['arm'], []).append(float(r['points']))
    d = []
    for pair, arms in sorted(by.items()):
        if len(arms.get(ref, [])) == 2 and len(arms.get(name, [])) == 2:
            d.append(50.0 * (sum(arms[name]) - sum(arms[ref])))
    print(f'{run}: {len(d)} pairs, {name} minus {ref} {sum(d)/len(d):+.1f}')
    diffs += d
rng = random.Random(20261207)
n = len(diffs)
means = sorted(sum(rng.choice(diffs) for _ in range(n)) / n for _ in range(20000))
print(f'pool: {n} pairs, {sum(diffs)/n:+.1f} [{means[500]:+.1f}, {means[19499]:+.1f}]')

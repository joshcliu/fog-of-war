#!/usr/bin/env python3
"""A study's arms by how fast the bots searched in each game (host load), as a description.

  python speed_split.py RUN REF_ARM

Per game the candidate's expansions per search second over its own moves 1 to 12 (from RUN/metrics). Prints the
run's speed quartiles, then per arm the score in games below and above the run's median speed, and each arm's
paired difference to REF_ARM over the seed pairs whose four games (both colours, both arms) all lie in one half.
"""
import collections
import json
import random
import sys


def main():
    run, ref = sys.argv[1], sys.argv[2]
    rows = [json.loads(line) for line in open(f'{run}/rows.jsonl')]
    speed = {}
    for r in rows:
        e = s = 0.
        try:
            for k, line in enumerate(open(f"{run}/metrics/{r['arm']}-{r['pair']:03d}-{r['color']}.candidate.jsonl")):
                if k >= 12:
                    break
                m = json.loads(line)
                m = m.get('metrics', m)
                if 'expansions' in m and m.get('searchSeconds'):
                    e += m['expansions']; s += m['searchSeconds']
        except (OSError, ValueError):
            pass
        if s:
            speed[(r['arm'], r['pair'], r['color'])] = e / s
    v = sorted(speed.values())
    med = v[len(v) // 2]
    print(f"{run}: {len(v)} games with a speed; expansions per search second, own moves 1-12: "
          f"p10 {v[len(v) // 10]:.0f}  p25 {v[len(v) // 4]:.0f}  median {med:.0f}  p75 {v[3 * len(v) // 4]:.0f}  p90 {v[9 * len(v) // 10]:.0f}")
    arms = sorted({r['arm'] for r in rows})
    pts = {(r['arm'], r['pair'], r['color']): r['points'] for r in rows}
    for half, name in ((0, 'slower half'), (1, 'faster half')):
        print(name)
        for arm in arms:
            g = [p for k, p in pts.items() if k[0] == arm and k in speed and (speed[k] >= med) == bool(half)]
            if g:
                print(f"  {arm:6s} {100 * sum(g) / len(g):5.1f}% of {len(g):3d}", end='')
            pairs = []
            for pair in sorted({k[1] for k in pts if k[0] == arm}):
                keys = [(a, pair, c) for a in (arm, ref) for c in ('white', 'black')]
                if arm != ref and all(k in pts and k in speed and (speed[k] >= med) == bool(half) for k in keys):
                    pairs.append(sum(pts[(arm, pair, c)] - pts[(ref, pair, c)] for c in ('white', 'black')) / 2)
            if pairs:
                rng = random.Random(5)
                boot = sorted(sum(rng.choice(pairs) for _ in pairs) / len(pairs) for _ in range(2000))
                print(f"   minus {ref} on {len(pairs):3d} whole pairs: {100 * sum(pairs) / len(pairs):+5.1f} [{100 * boot[50]:+.1f}, {100 * boot[1949]:+.1f}]", end='')
            print()


if __name__ == '__main__':
    main()

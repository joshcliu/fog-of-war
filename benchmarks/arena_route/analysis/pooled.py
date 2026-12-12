#!/usr/bin/env python3
"""Pool several run folders of the same study design and print each arm's score.

  pooled.py runs/v8-time runs/v8-time-b

Uncertainty is a bootstrap over seed pairs (both colours of a pair resampled together), and each
arm is also compared with the first arm named in --base on the pairs both have completed.
"""
import argparse
import json
from pathlib import Path
import random


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('runs', nargs='+')
    parser.add_argument('--base')
    a = parser.parse_args()
    pairs = {}
    for index, run in enumerate(a.runs):
        path = Path(run) / 'rows.jsonl'
        if not path.exists():
            continue
        for line in path.read_text().splitlines():
            row = json.loads(line)
            pairs.setdefault(row['arm'], {}).setdefault((index, row['pair']), {})[row['color']] = row['points']
    rng = random.Random(20261128)
    done = {arm: {k: sum(v.values()) / 2 for k, v in games.items() if len(v) == 2} for arm, games in pairs.items()}
    for arm, games in sorted(pairs.items()):
        points = [p for g in games.values() for p in g.values()]
        full = list(done[arm].values())
        boots = sorted(sum(rng.choice(full) for _ in full) / len(full) for _ in range(5000)) if full else [0]
        line = (f"{arm:12s} games {len(points):4d}  score {100 * sum(points) / len(points):5.1f}%  "
                f"95% [{100 * boots[int(.025 * len(boots))]:.1f}, {100 * boots[int(.975 * len(boots)) - 1]:.1f}]  "
                f"W/D/L {sum(p == 1 for p in points)}/{sum(p == .5 for p in points)}/{sum(p == 0 for p in points)}")
        if a.base and arm != a.base and a.base in done:
            shared = [k for k in done[arm] if k in done[a.base]]
            if shared:
                diffs = [done[arm][k] - done[a.base][k] for k in shared]
                boots = sorted(sum(rng.choice(diffs) for _ in diffs) / len(diffs) for _ in range(5000))
                line += (f"  | vs {a.base} on {len(shared)} shared pairs: {100 * sum(diffs) / len(diffs):+.1f} "
                         f"[{100 * boots[int(.025 * len(boots))]:+.1f}, {100 * boots[int(.975 * len(boots)) - 1]:+.1f}]")
        print(line)


if __name__ == '__main__':
    main()

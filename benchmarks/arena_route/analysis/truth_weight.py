#!/usr/bin/env python3
"""How much weight does the search give the true board, compared with an even share?

Reads arms run with FOW_TRUTH_SHARE set on a build that reports truthPrior, truthReachShare and
truthGroups. Lift = weight of the true board's group times the number of groups (1 = an even share).

  python truth_weight.py runs/boost-v1 [ARM ...]
"""
import collections
import glob
import json
import math
import sys


def main():
    run, arms = sys.argv[1], set(sys.argv[2:])
    rows = collections.defaultdict(list)
    for path in glob.glob(f'{run}/metrics/*.candidate.jsonl'):
        arm = path.split('/')[-1].split('-')[0]
        if arms and arm not in arms:
            continue
        for line in open(path):
            try:
                m = json.loads(line)
            except json.JSONDecodeError:
                continue
            if m.get('truthPrior', -1) is None or m.get('truthPrior', -1) < 0 or m.get('truthGroups', 0) < 2:
                continue
            g = m['truthGroups']
            rows[arm].append((g, m['truthPrior'] * g, m['truthReachShare'] * g, m.get('carriedWorlds', 0), m.get('freshWorlds', 0),
                              m.get('truthLikeShare', -1) * g))
    for arm, data in sorted(rows.items()):
        print(f'\n{arm}: {len(data)} searches with the true board among at least two groups')
        for label, keep in (('all', lambda r: True), ('2-31 groups', lambda r: r[0] < 32), ('32-255 groups', lambda r: 32 <= r[0] < 256),
                            ('256-2047 groups', lambda r: 256 <= r[0] < 2048), ('2048+ groups', lambda r: r[0] >= 2048),
                            ('no fresh boards', lambda r: r[4] == 0), ('some fresh boards', lambda r: r[4] > 0)):
            sub = [r for r in data if keep(r)]
            if not sub:
                continue
            lifts = sorted(r[1] for r in sub)
            reach = sorted(r[2] for r in sub)
            geo = math.exp(sum(math.log(max(x, 1e-9)) for x in lifts) / len(lifts))
            geo_reach = math.exp(sum(math.log(max(x, 1e-9)) for x in reach) / len(reach))
            like = sorted(r[5] for r in sub if r[5] >= 0)
            if like:
                geo_like = math.exp(sum(math.log(max(x, 1e-9)) for x in like) / len(like))
                print(f'  {label:18s} plausibility part alone: median {like[len(like) // 2]:6.2f}, geometric mean {geo_like:6.2f}, 10th {like[len(like) // 10]:5.2f}, '
                      f'90th {like[9 * len(like) // 10]:7.2f}, below 0.1 in {100 * sum(x < .1 for x in like) / len(like):.0f}%, above 3 in {100 * sum(x > 3 for x in like) / len(like):.0f}%')
            print(f'  {label:18s} n={len(sub):6d}  weight lift: median {lifts[len(lifts) // 2]:6.2f}, geometric mean {geo:6.2f}, '
                  f'10th {lifts[len(lifts) // 10]:5.2f}, 90th {lifts[9 * len(lifts) // 10]:7.2f} | reach part alone: median {reach[len(reach) // 2]:6.2f}, '
                  f'geometric mean {geo_reach:6.2f}, below 0.1 in {100 * sum(x < .1 for x in reach) / len(reach):.0f}%, above 3 in {100 * sum(x > 3 for x in reach) / len(reach):.0f}%')


if __name__ == '__main__':
    main()

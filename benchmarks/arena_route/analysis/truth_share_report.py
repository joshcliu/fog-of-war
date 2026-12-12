#!/usr/bin/env python3
"""What a truth lift did to the search's root boards: per arm, over the candidate's searches.

  python truth_share_report.py RUN

From the candidate's per-move metrics: how often the lift acted (truthLifted), the true board's share of the
root prior (truthPriorAll; -1 means the true board was not among the roots), how often it was among the roots,
and its rank in the belief by weight. Needs arms run with FOW_TRUTH_SHARE set (0 reports without using it).
"""
import collections
import glob
import json
import statistics
import sys

run = sys.argv[1]
arms = collections.defaultdict(lambda: collections.defaultdict(list))
for f in glob.glob(run + '/metrics/*.candidate.jsonl'):
    arm = f.rsplit('/', 1)[1].split('-')[0]
    for line in open(f):
        try:
            r = json.loads(line)
        except Exception:
            continue
        a = arms[arm]
        a['n'].append(1)
        if r.get('truthLifted') is not None:
            a['lifted'].append(r['truthLifted'])
        p = r.get('truthPriorAll')
        if p is not None:
            a['among'].append(p >= 0)
            if p >= 0:
                a['share'].append(p)
        if r.get('truthBeliefRank') is not None and r['truthBeliefRank'] >= 0:
            a['rank'].append(r['truthBeliefRank'])
        if r.get('positions'):
            a['belief'].append(r['positions'])
for arm in sorted(arms):
    a = arms[arm]
    share = sorted(a['share'])
    q = lambda x: share[int(x * (len(share) - 1))] if share else float('nan')
    print(f"{arm:5s} searches {len(a['n']):6d}  lift acted {100 * statistics.fmean(a['lifted']) if a['lifted'] else 0:5.1f}%  "
          f"true board among the roots {100 * statistics.fmean(a['among']) if a['among'] else 0:5.1f}%  "
          f"its share of the root prior when there: quartiles {q(.25):.3f} {q(.5):.3f} {q(.75):.3f} mean {statistics.fmean(share) if share else 0:.3f}  "
          f"rank in the belief median {statistics.median(a['rank']) if a['rank'] else -1:.0f}")

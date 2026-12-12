#!/usr/bin/env python3
"""How often each arm's played move differs from the top move of the solver's last pass, and from the top move
of the strategy averaged over the second half of the search (a study's candidate metrics).

  python3 final_rule_read.py RUN [ARM ...]
"""
import collections
import glob
import json
import statistics
import sys


def main():
    run, arms = sys.argv[1], sys.argv[2:]
    turns, off_last, off_mean, mean_off_last = (collections.Counter() for _ in range(4))
    shares = collections.defaultdict(list)
    for path in glob.glob(f'{run}/metrics/*.candidate.jsonl'):
        arm = path.split('/')[-1].split('-')[0]
        if arms and arm not in arms:
            continue
        for line in open(path):
            try:
                m = json.loads(line)
            except ValueError:
                continue
            if 'lastMove' not in m or m.get('decisionSource') != 'search':
                continue
            turns[arm] += 1
            off_last[arm] += m['move'] != m['lastMove']
            off_mean[arm] += m['move'] != m['meanMove']
            mean_off_last[arm] += m['meanMove'] != m['lastMove']
            shares[arm].append(m.get('meanShare') or 0.)
    for arm in sorted(turns):
        n = turns[arm]
        print(f"{arm:<5} turns {n:6d}  played is not the last pass's top {100 * off_last[arm] / n:5.1f}%  "
              f"not the average's top {100 * off_mean[arm] / n:5.1f}%  the two tops differ {100 * mean_off_last[arm] / n:5.1f}%  "
              f"average's top share median {statistics.median(shares[arm]):.2f}")


if __name__ == '__main__':
    main()

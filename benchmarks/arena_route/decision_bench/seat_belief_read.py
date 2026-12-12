#!/usr/bin/env python3
"""Read a belief replay of bench cases (belief_check output) by the cases' opponent.

  python seat_belief_read.py CASES.jsonl.gz BELIEF.txt [--us TEAM]

belief_check prints one line per turn that has a true board: game side ply boards tracked weight-against-even
rank ... Each case has one (its decision). Groups: cases against TEAM (default Fogitos / Greek Gift as given)
and the rest. Per group: cases, median ply, median belief size, share with the true board still held, among the
32 and the 256 heaviest, median weight against an even share, and the same within belief-size bands.
"""
import collections
import gzip
import json
import statistics
import sys


def main():
    cases = {}
    for line in gzip.open(sys.argv[1], 'rt'):
        c = json.loads(line)
        cases[c['id']] = c
    team = sys.argv[sys.argv.index('--us') + 1] if '--us' in sys.argv else None
    rows = {}
    for line in open(sys.argv[2]):
        p = line.split()
        if len(p) < 7 or p[0] not in cases:
            continue
        try:
            ply, boards, tracked, lift, rank = int(p[2]), int(p[3]), int(p[4]), float(p[5]), int(p[6])
        except ValueError:
            continue
        rows[p[0]] = (ply, boards, tracked, lift, rank)   # the last line of a case is its decision
    groups = collections.defaultdict(list)
    for i, r in rows.items():
        opp = cases[i].get('opponent') or '?'
        groups[('against ' + team) if team and team in opp else 'against others'].append(r)
        groups['all'].append(r)
    print(f'{sys.argv[2]}: {len(rows)} of {len(cases)} cases read')
    bands = ((1, 100, 'up to 100 boards'), (101, 10000, '101 to 10,000'), (10001, 10 ** 9, 'over 10,000'))
    for name in sorted(groups):
        rs = groups[name]
        def line(label, sel):
            if not sel:
                return
            held = [r for r in sel if r[2]]
            lifts = sorted(r[3] if r[2] else 0. for r in sel)
            print(f"   {label:22s} {len(sel):4d} cases  ply {statistics.median(r[0] for r in sel):5.0f}  boards {statistics.median(r[1] for r in sel):8.0f}"
                  f"  held {100 * len(held) / len(sel):5.1f}%  in 32 {100 * sum(1 for r in held if r[4] < 32) / len(sel):5.1f}%"
                  f"  in 256 {100 * sum(1 for r in held if r[4] < 256) / len(sel):5.1f}%  weight x even: median {statistics.median(lifts):7.2f}"
                  f"  lower quartile {lifts[len(lifts) // 4]:6.2f}  median rank {statistics.median(r[4] for r in held) if held else -1:6.0f}")
        print(name)
        line('all sizes', rs)
        for lo, hi, label in bands:
            line(label, [r for r in rs if lo <= r[1] <= hi])


main()

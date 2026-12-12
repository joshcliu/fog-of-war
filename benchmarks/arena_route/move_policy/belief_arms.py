#!/usr/bin/env python3
"""Compare belief_check outputs arm by arm and by game stage: how sharp, how sure, how often badly wrong.

  python belief_arms.py NAME=check.txt [NAME=check.txt ...]

Turns present in every file, by ply band. Per arm:
  lift      the true board's weight against an even share, geometric mean over the turns on which every arm
            still tracks it, and the log gain over the first arm
  128, 384  share of turns with the true board among the 128 and the 384 heaviest boards
  gone      share of turns on which the true board is no longer tracked
  tail      share of turns on which it is gone or holds under a tenth / under a hundredth of an even share
  sure      mean of (the true board's weight times the effective number of boards), beliefs of 20 boards or
            more: 1.00 if the weights mean what they say, under 1 if they are too sure of themselves
"""
import math
import sys

BANDS = ((0, 20, 'ply 0-19'), (20, 40, '20-39'), (40, 60, '40-59'), (60, 80, '60-79'), (80, 100, '80-99'), (100, 999, '100 on'), (0, 999, 'all'))


def load(path):
    rows = {}
    for line in open(path):
        t = line.split()
        if len(t) < 9 or t[2] == '-1':
            continue
        try:
            rows[(t[0], t[1], int(t[2]))] = (int(t[3]), t[4] == '1', float(t[5]), int(t[6]), float(t[7]))
        except ValueError:
            continue
    return rows


def main():
    arms = {}
    for spec in sys.argv[1:]:
        name, _, path = spec.partition('=')
        arms[name] = load(path)
    common = set.intersection(*(set(r) for r in arms.values()))
    print(f'{len(common)} turns in every arm')
    for low, high, label in BANDS:
        keys = [k for k in common if low <= k[2] < high]
        if not keys:
            continue
        both = [k for k in keys if all(r[k][1] and r[k][2] > 0 for r in arms.values())]
        print(f'{label} ({len(keys)} turns)')
        base = None
        for name, r in arms.items():
            g = sum(math.log(r[k][2]) for k in both) / max(1, len(both))
            base = g if base is None else base
            n = len(keys)
            top128 = sum(1 for k in keys if r[k][1] and r[k][3] < 128) / n
            top384 = sum(1 for k in keys if r[k][1] and r[k][3] < 384) / n
            gone = sum(1 for k in keys if not r[k][1]) / n
            tenth = sum(1 for k in keys if not r[k][1] or r[k][2] < .1) / n
            hundredth = sum(1 for k in keys if not r[k][1] or r[k][2] < .01) / n
            big = [k for k in keys if r[k][0] >= 20]
            sure = sum((r[k][2] / r[k][0]) * r[k][4] if r[k][1] else 0. for k in big) / max(1, len(big))
            print(f'   {name:6s} lift {math.exp(g):6.2f} ({g - base:+.2f})   128: {100 * top128:4.1f}%   384: {100 * top384:4.1f}%   gone {100 * gone:4.1f}%   '
                  f'tail {100 * tenth:4.1f}% / {100 * hundredth:4.1f}%   sure {sure:.2f}')


if __name__ == '__main__':
    main()

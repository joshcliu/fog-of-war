#!/usr/bin/env python3
"""Is the belief under- or over-confident? (from belief_check per-turn lines)

  python belief_sharpness.py CHECK.txt

Without CHECK_SHARP columns: the true board's share w and the share it would have if every weight were
squared, w*w*effective. With them (belief_check run with CHECK_SHARP=1): for each power p, the true board's
share after raising every weight to p and renormalising, share^p / sum of share^p. Per power: the mean change
of the true board's log share (above zero at p > 1 says the weights are under-confident, at p < 1
over-confident), the mean share itself, and the slope at p = 1 (mean of log share plus entropy), all turns and
by band of the number of boards. Turns where the true board is not tracked are left out (their share is zero at
every power).
"""
import math
import sys

POWERS = (.25, .5, .7, .85, 1.15, 1.3, 1.5, 2.)
BANDS = (('all', 2, 10 ** 9), ('2 to 100 boards', 2, 100), ('101 to 1,000', 101, 1000), ('1,001 to 10,000', 1001, 10000), ('over 10,000', 10001, 10 ** 9))


def main():
    rows, sharp = [], []
    for line in open(sys.argv[1]):
        p = line.split()
        if len(p) < 15 or p[1] not in ('w', 'b'):
            continue
        boards, found, lift, rank, eff = int(p[3]), int(p[4]), float(p[5]), int(p[6]), float(p[7])
        if boards < 2:
            continue
        rows.append((boards, found, lift / boards if found else 0., rank, eff))
        if len(p) >= 18 + len(POWERS) and p[15] == 'S' and found and float(p[16]) > 0:
            sharp.append((boards, float(p[16]), float(p[17]), [float(x) for x in p[18:18 + len(POWERS)]]))
    print(f'{len(rows)} turns with two or more boards; true board tracked on {sum(r[1] for r in rows)}')
    if not sharp:
        for name, lo, hi in BANDS:
            part = [r for r in rows if lo <= r[0] <= hi and r[1] and r[2] > 0]
            if not part:
                continue
            gain = sorted(math.log(r[2] * r[4]) for r in part)
            print(f'{name:16s} {len(part):6d} turns: log share over even {sum(math.log(r[2] * r[0]) for r in part) / len(part):+.2f}; squaring changes the true board\'s log share by '
                  f'{sum(gain) / len(gain):+.3f} (quartiles {gain[len(gain) // 4]:+.2f}, {gain[len(gain) // 2]:+.2f}, {gain[3 * len(gain) // 4]:+.2f}; up on '
                  f'{100 * sum(g > 0 for g in gain) / len(gain):.0f}% of turns); mean share {100 * sum(r[2] for r in part) / len(part):.1f}% to '
                  f'{100 * sum(min(1., r[2] * r[2] * r[4]) for r in part) / len(part):.1f}%; heaviest board is the true one on {100 * sum(r[3] == 0 for r in part) / len(part):.1f}%')
        return
    print('power:           ' + ''.join(f'{p:>9.2f}' for p in POWERS[:4]) + f'{1.:>9.2f}' + ''.join(f'{p:>9.2f}' for p in POWERS[4:]) + '   slope at 1')
    for name, lo, hi in BANDS:
        part = [r for r in sharp if lo <= r[0] <= hi]
        if not part:
            continue
        n = len(part)
        change = [sum((p - 1.) * math.log(r[1]) - math.log(r[3][k]) for r in part) / n for k, p in enumerate(POWERS)]
        share = [sum(r[1] ** p / r[3][k] for r in part) / n for k, p in enumerate(POWERS)]
        slope = sum(math.log(r[1]) + r[2] for r in part) / n
        base = sum(r[1] for r in part) / n
        print(f'{name:16s} log share ' + ''.join(f'{c:+9.3f}' for c in change[:4]) + f'{0.:+9.3f}' + ''.join(f'{c:+9.3f}' for c in change[4:]) + f'   {slope:+.3f}   ({n} turns)')
        print(f'{"":16s} mean share' + ''.join(f'{100 * c:8.1f}%' for c in share[:4]) + f'{100 * base:8.1f}%' + ''.join(f'{100 * c:8.1f}%' for c in share[4:]))


if __name__ == '__main__':
    main()

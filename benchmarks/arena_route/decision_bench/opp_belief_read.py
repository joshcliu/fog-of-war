#!/usr/bin/env python3
"""Read belief_check output of the opponent's seat (src/opp-seat.sh): how well a bot in the opponent's seat,
with our shipped belief, places the candidate's men. One label per arm.

  python3 opp_belief_read.py LABEL=FILE [LABEL=FILE ...]

Per arm and ply band: turns, median boards held, share of turns with the true board still held, share with
it among the 256 heaviest, median weight against an even share; then per game side whether it was ever lost.
Lines: id colour ply boards held weight-against-even rank ...
"""
import collections
import statistics
import sys

BANDS = ((0, 20, '0-19'), (20, 40, '20-39'), (40, 60, '40-59'), (60, 80, '60-79'), (80, 10 ** 6, '80+'))


def main():
    for spec in sys.argv[1:]:
        label, path = spec.split('=', 1)
        rows = collections.defaultdict(list)
        lost = collections.defaultdict(bool)
        for line in open(path):
            p = line.split()
            if len(p) < 7:
                continue
            try:
                ply, boards, held, lift, rank = int(p[2]), int(p[3]), int(p[4]), float(p[5]), int(p[6])
            except ValueError:
                continue
            if ply < 0:            # the per-game marker line, not a turn
                continue
            lost[p[0]] |= held == 0
            for low, high, name in BANDS:
                if low <= ply < high:
                    rows[name].append((boards, held, lift, rank))
        print(f"{label}: {len(lost)} game sides, true board lost at some turn in {sum(lost.values())}")
        for _, _, name in BANDS:
            r = rows[name]
            if not r:
                continue
            held = [x for x in r if x[1]]
            in256 = sum(1 for x in held if 0 <= x[3] < 256)
            lifts = [x[2] if x[1] else 0. for x in r]
            print(f"   ply {name:<6} turns {len(r):5d}  boards median {statistics.median(x[0] for x in r):8.0f}  "
                  f"held {100 * len(held) / len(r):5.1f}%  in 256 {100 * in256 / len(r):5.1f}%  "
                  f"weight x even median {statistics.median(lifts):7.2f}")


if __name__ == '__main__':
    main()

#!/usr/bin/env python3
"""From belief_check "R" lines: is the belief's chance that one of our pieces is attacked accurate, and how
much of that chance had the pieces we actually lost?

  python piece_risk_report.py check.txt

By band of the weighted share of the belief on which an enemy man attacks the piece after our move: pieces,
mean share, how often the opponent captured it on its reply; split by whether another own man guards it.
Then, for the pieces captured: how the belief's share was spread.
"""
import collections
import sys

BANDS = ((0, .005), (.005, .02), (.02, .05), (.05, .1), (.1, .2), (.2, .4), (.4, .7), (.7, 1.01))
WORTH = {'n': 3, 'b': 3, 'r': 5, 'q': 9}


def main():
    rows = []
    for line in open(sys.argv[1]):
        t = line.split()
        if len(t) == 11 and t[0] == 'R':
            rows.append(dict(piece=t[5], guarded=t[6] == '1', weight=float(t[7]), boards=float(t[8]), taken=t[9] == '1', n=int(t[10]), game=t[1]))
    games = len({r['game'] for r in rows})
    print(f'{len(rows)} piece-turns in {games} games; {sum(r["taken"] for r in rows)} captured on the reply')
    for label, chosen in (('not guarded', False), ('guarded', True)):
        sub = [r for r in rows if r['guarded'] == chosen]
        print(f'  {label}: {len(sub)} piece-turns')
        print(f"    {'share of belief attacking it':>30s}{'piece-turns':>13s}{'mean share':>12s}{'captured':>10s}{'observed':>10s}{'share by boards':>17s}")
        for low, high in BANDS:
            band = [r for r in sub if low <= r['weight'] < high]
            if band:
                print(f"    {f'{100 * low:.1f}-{100 * min(high, 1):.0f}%':>30s}{len(band):13d}{100 * sum(r['weight'] for r in band) / len(band):11.1f}%"
                      f"{sum(r['taken'] for r in band):10d}{100 * sum(r['taken'] for r in band) / len(band):9.1f}%{100 * sum(r['boards'] for r in band) / len(band):16.1f}%")
    taken = [r for r in rows if r['taken']]
    worth = sum(WORTH[r['piece']] for r in taken)
    print(f'  pieces captured: {len(taken)} ({worth / max(games, 1):.2f} pawns of pieces a game)')
    for low, high in BANDS:
        band = [r for r in taken if low <= r['weight'] < high]
        if band:
            print(f"    belief gave {100 * low:.1f}-{100 * min(high, 1):.0f}%: {len(band)} pieces ({100 * len(band) / len(taken):.0f}%), "
                  f"{100 * sum(WORTH[r['piece']] for r in band) / worth:.0f}% of their worth; guarded {sum(r['guarded'] for r in band)}")


if __name__ == '__main__':
    main()

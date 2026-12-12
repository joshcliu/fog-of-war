#!/usr/bin/env python3
"""How well the belief knows the opponent king's square, from belief_check's CHECK_KING=1 output.

  python king_share_report.py E.txt [E.txt ...]

Every T line with a "K" block gives, for one of our turns in a replayed game: the share of the belief's weight on
boards with the opponent's king on its true square, the plain share of boards, the share of the belief's
favourite square, whether that square is the true one, the number of squares held, the entropy over squares and
the true square. Printed by stage of the game (the ply of the turn):

  share on the true square   mean and median, and the share of turns under 10% and over 90%
  favourite right            how often the belief's favourite square is the true one, beside the mean share it
                             gives its favourite (the two agree when the belief is calibrated)
  squares                    mean number of squares the belief holds for the king
  static                     for comparison, a table that knows only the side and the ply (how often kings stood
                             on each square at that ply in these same games, so slightly flattering): its mean
                             share on the true square and how often its favourite is right

and by where the king truly stands (home square, castled short, castled long, elsewhere).
"""
import collections
import sys

BANDS = [(0, 12), (12, 24), (24, 40), (40, 60), (60, 90), (90, 10**6)]


def band(ply):
    for lo, hi in BANDS:
        if lo <= ply < hi:
            return f'{lo}-{hi - 1}' if hi < 10**6 else f'{lo}+'


def place(square, side):
    """The opponent king's true square, named from the opponent's own side of the board."""
    rank, file = divmod(square, 8)
    home = 7 if side == 'w' else 0   # we are `side`; the opponent's back rank
    if rank != home:
        return 'off the back rank'
    return {4: 'home square', 6: 'castled short (g)', 2: 'castled long (c)', 1: 'castled long (b)'}.get(file, 'elsewhere on the back rank')


def main():
    rows = []
    for path in sys.argv[1:]:
        for line in open(path):
            t = line.split()
            if 'K' not in t:
                continue
            k = t.index('K')
            share, boards, top, right, held, spread, at = t[k + 1:k + 8]
            if int(at) < 0:
                continue
            rows.append(dict(game=t[0], side=t[1], ply=int(t[2]), n=int(t[3]), share=float(share), boards=float(boards),
                             top=float(top), right=int(right), held=int(held), at=int(at)))
    if not rows:
        sys.exit('no K block found (run belief_check with CHECK_KING=1)')
    static = collections.defaultdict(collections.Counter)
    for r in rows:
        static[(r['side'], r['ply'] // 4)][r['at']] += 1
    for r in rows:
        c = static[(r['side'], r['ply'] // 4)]
        total = sum(c.values())
        r['static'] = c[r['at']] / total
        r['static_right'] = int(c.most_common(1)[0][0] == r['at'])

    def show(label, group):
        n = len(group)
        if not n:
            return
        shares = sorted(r['share'] for r in group)
        mean = lambda key: sum(r[key] for r in group) / n
        print(f"  {label:26s} {n:6d} | {100 * mean('share'):5.1f}% {100 * shares[n // 2]:5.1f}% "
              f"{100 * sum(s < .1 for s in shares) / n:5.1f}% {100 * sum(s > .9 for s in shares) / n:5.1f}% | "
              f"{100 * mean('right'):5.1f}% {100 * mean('top'):5.1f}% | {mean('held'):5.1f} | "
              f"{100 * mean('static'):5.1f}% {100 * mean('static_right'):5.1f}%")

    print(f'{len(rows)} turns in {len({(r["game"], r["side"]) for r in rows})} game sides')
    head = ('  group                       turns | share on the true square: mean, median, turns under 10%, over 90% | '
            'favourite right, its mean share | squares held | static table: share, favourite right')
    print('\nBy stage (ply of our turn)')
    print(head)
    for lo, hi in BANDS:
        show(band(lo), [r for r in rows if lo <= r['ply'] < hi])
    show('all', rows)
    print('\nBy where the king truly stands')
    print(head)
    groups = collections.defaultdict(list)
    for r in rows:
        groups[place(r['at'], r['side'])].append(r)
    for label, group in sorted(groups.items(), key=lambda kv: -len(kv[1])):
        show(label, group)
    print('\nBy size of the belief')
    print(head)
    for lo, hi in ((1, 2), (2, 100), (100, 10000), (10000, 10**9)):
        show(f'{lo} to {hi - 1} boards' if hi < 10**9 else f'{lo}+ boards', [r for r in rows if lo <= r['n'] < hi])


if __name__ == '__main__':
    main()

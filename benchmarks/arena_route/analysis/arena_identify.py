#!/usr/bin/env python3
"""Can a top-20 team be told from the seconds it takes over its first two moves? Leave-one-out on saved replays.

  python arena_identify.py FINGERPRINTS.json [TOLERANCE] [FIXED_SPREAD]

FINGERPRINTS.json is what arena_fingerprints.py writes: for the live version of every top-20 team, the seconds on
its first and second move in each saved game, by colour. A team has a fixed signature with a colour when both times
vary by at most FIXED_SPREAD (0.3 s) over its games (three games or more). A game is given to a team when both
times lie within TOLERANCE (0.15 s) of the range of that team's other games; teams whose ranges then cannot be told
apart are one class. Printed: the classes; for every team with a fixed signature, how many of its games are given
to its own class when left out; and for every game of a team without one, whether it would be taken for a fixed
team (a false alarm). "First only" is the same with the first time alone, which is all a bot playing White has
before its second move.
"""
import collections
import json
import sys


def main():
    data = json.load(open(sys.argv[1]))['teams']
    tol = float(sys.argv[2]) if len(sys.argv) > 2 else .15
    spread = float(sys.argv[3]) if len(sys.argv) > 3 else .3
    for colour in ('white', 'black'):
        games = {t: [(g['first'], g['second']) for g in v[colour]] for t, v in data.items()}
        fixed = {t: g for t, g in games.items() if len(g) >= 3
                 and all(max(x[i] for x in g) - min(x[i] for x in g) <= spread for i in (0, 1))}
        loose = {t: g for t, g in games.items() if t not in fixed}

        def hit(sample, others, moves):
            return bool(others) and all(min(o[i] for o in others) - tol <= sample[i] <= max(o[i] for o in others) + tol
                                        for i in moves)

        print(f'\nOpponent playing {colour}: {len(fixed)} teams with a fixed signature, {len(loose)} without '
              f'({", ".join(f"{t} ({len(g)})" for t, g in loose.items())})')
        for label, moves in (('first and second move', (0, 1)), ('first move only', (0,))):
            print(f'  {label}:')
            total = own = alone = 0
            for t, g in fixed.items():
                mine = shared = 0
                partners = collections.Counter()
                for k, sample in enumerate(g):
                    rest = g[:k] + g[k + 1:]
                    if hit(sample, rest, moves):
                        mine += 1
                    also = [u for u, h in fixed.items() if u != t and hit(sample, h, moves)]
                    shared += bool(also)
                    partners.update(also)
                total += len(g); own += mine; alone += mine - shared if mine >= shared else 0
                lo = [min(x[i] for x in g) for i in (0, 1)]
                hi = [max(x[i] for x in g) for i in (0, 1)]
                print(f'    {t[:20]:20s} {lo[0]:5.2f}-{hi[0]:5.2f} then {lo[1]:5.2f}-{hi[1]:5.2f}: own {mine}/{len(g)}'
                      + (f', shared with {", ".join(f"{u} ({n})" for u, n in partners.items())}' if partners else ''))
            alarms = collections.Counter()
            n = 0
            for t, g in loose.items():
                for sample in g:
                    n += 1
                    for u, h in fixed.items():
                        if hit(sample, h, moves):
                            alarms[(t, u)] += 1
            print(f'    fixed teams: {own} of {total} games given to their own signature; false alarms from the '
                  f'{n} games of teams without one: {sum(alarms.values())}'
                  + (' (' + ', '.join(f'{t} taken for {u}: {k}' for (t, u), k in alarms.most_common()) + ')' if alarms else ''))


if __name__ == '__main__':
    main()

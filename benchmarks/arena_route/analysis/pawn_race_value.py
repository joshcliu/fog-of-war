#!/usr/bin/env python3
"""Does the side with the further pawns win from level material? Arena replays or a study's games.

  python pawn_race_value.py DIR [DIR ...] [--within 1] [--teams A,B]

At plies 40, 60, 80, 100 of every game where material is within WITHIN points: compare the two sides on
  far      steps from the start of the furthest own pawn
  sum      steps over all own pawns
  adv      own pawns three or more steps on (fifth rank or beyond)
  passed   own pawns with no enemy pawn ahead on their file or a neighbouring one
  run      passed pawns three or more steps on
  hidden   pawns three or more steps on that the other side does not see
  men      own men in all (control: a count that should not matter at level material)
and give the score of the side with more (ties left out), with the number of games. With --teams only games of
those teams are read, from their seat: the team's score when it has more, and when it has fewer.
"""
import collections
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from arena_blind_exposure import games_in  # noqa: E402

V = {'p': 1, 'n': 3, 'b': 3, 'r': 5, 'q': 9, 'k': 0}


def measures(board, white, other_view):
    me, foe = ('P', 'p') if white else ('p', 'P')
    own = [s for s, c in enumerate(board) if c == me]
    theirs = [s for s, c in enumerate(board) if c == foe]
    step = (lambda s: s // 8 - 1) if white else (lambda s: 6 - s // 8)

    def passed(s):
        f, r = s % 8, s // 8
        for t in theirs:
            if abs(t % 8 - f) <= 1 and ((t // 8 > r) if white else (t // 8 < r)):
                return False
        return True
    steps = [step(s) for s in own]
    pas = [s for s in own if passed(s)]
    return {
        'far': max(steps) if steps else 0,
        'sum': sum(steps),
        'adv': sum(1 for x in steps if x >= 3),
        'passed': len(pas),
        'run': sum(1 for s in pas if step(s) >= 3),
        'hidden': sum(1 for s in own if step(s) >= 3 and other_view and other_view[s] == '?'),
        'men': sum(1 for c in board if c.isalpha() and c.isupper() == white),
    }


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    dirs = [a for a in args if os.path.isdir(a)]
    within, teams = 1, None
    for i, a in enumerate(sys.argv):
        if a == '--within':
            within = int(sys.argv[i + 1])
        if a == '--teams':
            teams = set(sys.argv[i + 1].split(','))
    names = ['far', 'sum', 'adv', 'passed', 'run', 'hidden', 'men']
    C = collections.defaultdict(collections.Counter)
    for g in games_in(dirs):
        fr = g['frames']
        res = {'1-0': 1., '0-1': 0., '1/2-1/2': .5}[g['result']]
        for ply in (40, 60, 80, 100):
            if ply >= len(fr) - 1:
                continue
            b = fr[ply]['board']
            mat = sum(V[c.lower()] * (1 if c.isupper() else -1) for c in b if c.isalpha())
            if abs(mat) > within:
                continue
            w = measures(b, True, fr[ply].get('black'))
            k = measures(b, False, fr[ply].get('white'))
            for name in names:
                if teams:
                    for colour, mine, other, score in (('white', w, k, res), ('black', k, w, 1 - res)):
                        if g[colour] in teams and mine[name] != other[name]:
                            tag = 'more' if mine[name] > other[name] else 'fewer'
                            C[(ply, name)][tag] += 1
                            C[(ply, name)][tag + ' score'] += score
                else:
                    if w[name] != k[name]:
                        C[(ply, name)]['n'] += 1
                        C[(ply, name)]['score'] += res if w[name] > k[name] else 1 - res
                    C[(ply, name)]['all'] += 1
    for ply in (40, 60, 80, 100):
        if teams:
            print(f"ply {ply}: " + ' | '.join(f"{name} more {100 * C[(ply, name)]['more score'] / max(1, C[(ply, name)]['more']):3.0f}% ({C[(ply, name)]['more']}) fewer {100 * C[(ply, name)]['fewer score'] / max(1, C[(ply, name)]['fewer']):3.0f}% ({C[(ply, name)]['fewer']})" for name in names))
        else:
            print(f"ply {ply} ({C[(ply, 'far')]['all']} level games): " + ' | '.join(f"{name} {100 * C[(ply, name)]['score'] / max(1, C[(ply, name)]['n']):4.1f}% ({C[(ply, name)]['n']})" for name in names))


if __name__ == '__main__':
    main()

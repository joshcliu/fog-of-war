#!/usr/bin/env python3
"""How the first lasting material lead of a game arises, per team, from arena replays or a study's games.

  python lead_origin.py DIR [DIR ...] [--teams A,B] [--min-games N] [--versus] [--lead 3]

A lead: the first frame at which one side is LEAD points up (P1 N3 B3 R5 Q9) and still is four frames on (or at
the game's end). The frame is a capture by the side that goes ahead (W) of a man X of the side that falls
behind (L), taken by a man Y. Classes, read from L's seat:
  capture answered   L's own move just before was a capture landing on that square (it took and was retaken)
  moved man          L's move just before put X on that square without capturing
  exposed            X stood; Y did not attack it after W's move before, so L's own move opened it
  new attack         X stood; Y attacked it after W's move before and not after W's move before that
  old attack         X stood; Y had attacked it for two W moves or more
each split by whether L saw Y (its view after its own last move). Per team: how often it gets the first lead,
loses it, or neither, with its score in each; the classes of the leads it lost and of those it won, per 100
games; and the same for every net loss of two points or more across an own move and the reply (all of them,
not only the first lead), per 100 own moves. Reads saved files only.
"""
import collections
import os
import sys

import chess

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from arena_blind_exposure import games_in, to_board  # noqa: E402

V = {'p': 1, 'n': 3, 'b': 3, 'r': 5, 'q': 9, 'k': 0}
KINDS = ['capture answered', 'moved man', 'exposed', 'new attack', 'old attack', 'other']


def material(text):
    w = sum(V[c.lower()] for c in text if c.isalpha() and c.isupper())
    b = sum(V[c.lower()] for c in text if c.isalpha() and c.islower())
    return w - b


def sq(name):
    return chess.parse_square(name)


def classify(frames, e, w_white):
    """The capture at frame e by W (white if w_white). Returns (kind, seen, victim letter) or None."""
    if e < 3:
        return None
    cur, prev = frames[e], frames[e - 1]
    mv = cur.get('move')
    if not mv or len(mv) < 4:
        return None
    lkey = 'black' if w_white else 'white'
    mine = (lambda c: c.islower()) if w_white else (lambda c: c.isupper())   # L's men
    gone = [s for s in range(64) if prev['board'][s].isalpha() and mine(prev['board'][s]) and not (cur['board'][s].isalpha() and mine(cur['board'][s]))]
    if len(gone) != 1:
        return None
    s = gone[0]
    x = prev['board'][s].lower()
    y_from = sq(mv[:2])
    view = prev.get(lkey)
    seen = None if not view else view[y_from] != '?'
    lm = prev.get('move')
    wcol = chess.WHITE if w_white else chess.BLACK
    if lm and len(lm) >= 4 and sq(lm[2:4]) == s:
        before = frames[e - 2]['board'][s]
        kind = 'capture answered' if before.isalpha() and not mine(before) else 'moved man'
        return kind, seen, x

    def attacked(i):
        if i < 0:
            return False
        b = frames[i]['board']
        if not (b[s].isalpha() and mine(b[s])) or not (b[y_from].isalpha() and not mine(b[y_from])):
            return False
        return y_from in to_board(b, not w_white).attackers(wcol, s)
    if not attacked(e - 2):
        return 'exposed', seen, x
    return ('old attack' if attacked(e - 4) else 'new attack'), seen, x


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    dirs = [a for a in args if os.path.isdir(a)]
    teams, min_games, lead, versus = None, 20, 3, '--versus' in sys.argv
    for i, a in enumerate(sys.argv):
        if a == '--teams':
            teams = set(sys.argv[i + 1].split(','))
        if a == '--min-games':
            min_games = int(sys.argv[i + 1])
        if a == '--lead':
            lead = int(sys.argv[i + 1])
    T = collections.defaultdict(collections.Counter)
    for g in games_in(dirs):
        frames = g['frames']
        n = len(frames)
        if n < 12:
            continue
        m = [material(f['board']) for f in frames]
        first = None
        for i in range(1, n):
            if abs(m[i]) >= lead and abs(m[i - 1]) < lead:
                j = min(n - 1, i + 4)
                if all(abs(m[k]) >= lead and (m[k] > 0) == (m[i] > 0) for k in range(i, j + 1)):
                    first = i
                    break
        res = {'1-0': 1., '0-1': 0., '1/2-1/2': .5}[g['result']]
        for colour in ('white', 'black'):
            white = colour == 'white'
            name = g[colour]
            if teams and name not in teams:
                continue
            ver = g.get(colour + 'Version')
            other = g['black' if white else 'white']
            key = f"{name} against {other}" if versus else (f"{name} v{ver}" if ver is not None else name)
            c = T[key]
            score = res if white else 1. - res
            c['games'] += 1
            c['score'] += score
            if first is None:
                c['no lead'] += 1
                c['no lead score'] += score
            else:
                ahead = (m[first] > 0) == white
                tag = 'ahead' if ahead else 'behind'
                c[tag] += 1
                c[tag + ' score'] += score
                c[tag + ' ply'] += first
                k = classify(frames, first, m[first] > 0)
                kind = 'other' if k is None else k[0] + (' (unseen)' if k[1] is False else ' (seen)' if k[1] else '')
                c[tag + ': ' + kind] += 1
                if k is not None:
                    c[tag + ' victim ' + k[2]] += 1
            # every net loss of two or more across an own move and the reply
            for i in range(2 if white else 3, n - 1, 2):   # frame i-1 is this side's move, frame i the reply
                own = i - 1
                if (own % 2 == 1) != white:
                    continue
            for own in range(1 if white else 2, n - 1, 2):
                sign = 1 if white else -1
                c['own moves'] += 1
                drop = sign * (m[own + 1] - m[own - 1])
                if drop <= -2:
                    k = classify(frames, own + 1, not white)
                    kind = 'other' if k is None else k[0] + (' (unseen)' if k[1] is False else ' (seen)' if k[1] else '')
                    c['drop: ' + kind] += 1
                    c['drops'] += 1
                opp = own + 1
                if opp + 1 < n:
                    gain = sign * (m[opp + 1] - m[opp - 1])
                    c['opp moves'] += 1
                    if gain >= 2:
                        k = classify(frames, opp + 1, white)
                        kind = 'other' if k is None else k[0] + (' (unseen)' if k[1] is False else ' (seen)' if k[1] else '')
                        c['gift: ' + kind] += 1
                        c['gifts'] += 1
    order = sorted((k for k in T if T[k]['games'] >= min_games), key=lambda k: -T[k]['score'] / T[k]['games'])
    cols = [k + s for k in KINDS[:5] for s in (' (unseen)', ' (seen)')] + ['other']
    print(f"First lasting lead of {lead}+ points. Per team: games, score; first lead won / lost / none as share of games with the score in each; mean ply of the lead won, lost")
    for key in order:
        c = T[key]
        n = c['games']

        def part(tag):
            k = c[tag]
            return f"{100 * k / n:4.0f}% ({100 * c[tag + ' score'] / k:3.0f}%)" if k else "   0% (  -)"
        print(f"  {key:34s} {n:4d} {100 * c['score'] / n:5.1f}% | won {part('ahead')} lost {part('behind')} none {part('no lead')} | ply {c['ahead ply'] / max(1, c['ahead']):4.0f} {c['behind ply'] / max(1, c['behind']):4.0f}")
    for tag, title in (('behind', 'Leads LOST, per 100 games, by how the man went'), ('ahead', 'Leads WON, per 100 games, by how the opponent\'s man went')):
        print(f"\n{title}: " + '; '.join(cols) + " | victim p n b r q")
        for key in order:
            c = T[key]
            n = c['games']
            print(f"  {key:34s} " + ' '.join(f"{100 * c[tag + ': ' + k] / n:5.1f}" for k in cols) + " | " + ' '.join(f"{100 * c[tag + ' victim ' + x] / n:4.1f}" for x in 'pnbrq'))
    for tag, total, moves, title in (('drop', 'drops', 'own moves', 'Net losses of 2+ across an own move and the reply, per 100 own moves'), ('gift', 'gifts', 'opp moves', 'Net gains of 2+ across an opponent move and our reply, per 100 opponent moves')):
        print(f"\n{title}: all; " + '; '.join(cols))
        for key in order:
            c = T[key]
            n = max(1, c[moves])
            print(f"  {key:34s} {100 * c[total] / n:5.2f} | " + ' '.join(f"{100 * c[tag + ': ' + k] / n:5.2f}" for k in cols))


if __name__ == '__main__':
    main()

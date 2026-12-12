#!/usr/bin/env python3
"""What the king steps onto unseen attackers look like, from a study's games (or arena replays).

  python walkin_cases.py NAMES GAMES_DIR [GAMES_DIR ...]

NAMES: comma list of the sides to read (arm or team names). For every game such a side ends by leaving its
king capturable to men it does not see: was the last move a king move (walk-in) or not; material before it;
was the king attacked by a man in view before the move (it had to do something); open-line weight (as the
shelter term counts lines: 1 at distance two, 0.3 further) at the square left and the square reached; whether
another king step or any other legal move would have left the king safe on the true board, and with what
weight. Reads saved files only.
"""
import collections
import os
import sys

import chess

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from arena_blind_exposure import games_in, to_board  # noqa: E402
from arena_shelter_kinds import rays  # noqa: E402
from arena_shelter_value import view_of, text_of  # noqa: E402

V = {'p': 1, 'n': 3, 'b': 3, 'r': 5, 'q': 9, 'k': 0}


def weight(board, view, white):
    rr = rays(board, view, white)
    if rr is None:
        return None
    out, _ = rr
    enemy = (lambda c: c.islower()) if white else (lambda c: c.isupper())
    alive = collections.Counter(c.lower() for c in board if c.isalpha() and enemy(c))
    seen = collections.Counter(c.lower() for s, c in enumerate(board) if c.isalpha() and enemy(c) and view[s] != '?')
    hidden = alive - seen
    st = 1. if hidden['q'] + hidden['r'] else .4 if alive['q'] + alive['r'] else 0.
    di = 1. if hidden['q'] + hidden['b'] else .4 if alive['q'] + alive['b'] else 0.
    return sum((st if i < 4 else di) * (1. if d == 2 else .3) for i, d in enumerate(out) if d)


def main():
    names = set(sys.argv[1].split(','))
    stats = collections.defaultdict(collections.Counter)
    lists = collections.defaultdict(lambda: collections.defaultdict(list))
    for g in games_in([a for a in sys.argv[2:] if os.path.isdir(a)]):
        if g.get('reason') != 'King capturable' or g['result'] not in ('1-0', '0-1'):
            continue
        loser = 'black' if g['result'] == '1-0' else 'white'
        name = g[loser]
        if name not in names:
            continue
        frames = g['frames']
        white = loser == 'white'
        kch = 'K' if white else 'k'
        last, prev = frames[-1], frames[-2]
        ksq = last['board'].find(kch)
        if ksq < 0 or loser not in last or loser not in prev:
            continue
        foe = chess.BLACK if white else chess.WHITE
        att = list(to_board(last['board'], not white).attackers(foe, ksq))
        c = stats[name]
        c['king lost'] += 1
        if not att or any(last[loser][a] != '?' for a in att):
            c['attacker in view'] += 1
            continue
        c['blind'] += 1
        ksq0 = prev['board'].find(kch)
        walk = ksq0 != ksq
        kind = 'walk-in' if walk else 'other move'
        c[kind] += 1
        mat = sum(V[x.lower()] for x in prev['board'] if x.isalpha() and (x.isupper() == white)) - \
            sum(V[x.lower()] for x in prev['board'] if x.isalpha() and (x.isupper() != white))
        c[kind + ': behind by 3+'] += mat <= -3
        c[kind + ': ahead by 3+'] += mat >= 3
        pb = to_board(prev['board'], white)
        seen_attack = any(prev[loser][a] != '?' for a in pb.attackers(foe, ksq0))
        blind_before = any(prev[loser][a] == '?' for a in pb.attackers(foe, ksq0))
        c[kind + ': king attacked by a man in view before'] += seen_attack
        c[kind + ': unseen attack already stood before'] += blind_before
        w0 = weight(prev['board'], prev[loser], white)
        w1 = weight(last['board'], last[loser], white)
        lists[name][kind + ' weight left'].append(w0)
        lists[name][kind + ' weight reached'].append(w1)
        lists[name][kind + ' ply'].append(len(frames) - 1)
        # alternatives on the true board
        safe_all = safe_king = 0
        best_king = None
        for m in pb.pseudo_legal_moves:
            pb.push(m)
            t = text_of(pb)
            k2 = t.find(kch)
            ok = k2 >= 0 and not pb.attackers(foe, k2)
            if ok:
                safe_all += 1
                if m.from_square == ksq0:
                    safe_king += 1
                    w = weight(t, view_of(pb, white), white)
                    best_king = w if best_king is None else min(best_king, w)
            pb.pop()
        c[kind + ': some legal move was safe'] += safe_all > 0
        if walk:
            c['walk-in: another king step was safe'] += safe_king > 0
            c['walk-in: a safe king step had less weight than the one played'] += best_king is not None and best_king < w1 - 1e-9
            c['walk-in: staying put (any non-king move) was safe'] += (safe_all - safe_king) > 0
            c['walk-in: reached square had weight 0'] += w1 == 0
            c['walk-in: reached weight above the square left'] += w1 > w0 + 1e-9
    for name in sorted(stats):
        c = stats[name]
        print(f"{name}: kings lost {c['king lost']}, attacker in view {c['attacker in view']}, to unseen men {c['blind']}: walk-ins {c['walk-in']}, other moves {c['other move']}")
        for k in sorted(c):
            if ':' in k:
                base = c[k.split(':')[0]]
                print(f"    {k:70s} {c[k]:4d} of {base}")
        for k in sorted(lists[name]):
            v = sorted(lists[name][k])
            print(f"    {k:70s} mean {sum(v) / len(v):5.2f}  median {v[len(v) // 2]:5.2f}  n {len(v)}")


if __name__ == '__main__':
    main()

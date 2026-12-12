#!/usr/bin/env python3
"""What an open line at the king costs, from saved replays (true boards and each side's own view).

  python arena_shelter_value.py TEAM REPLAY_DIR [REPLAY_DIR ...]

Uses the same open-line count as arena_blind_exposure.py (from the side's own view after its move).
  1. Hazard ahead: open lines after a side's move k against the king being taken by a man the side did not see
     at the opponent's next move or the one after (so the count is read BEFORE the attack exists).
  2. Level positions: at plies 40, 60 and 80 with material level (within 1), the score of the side whose king
     has fewer open lines, by the size of the difference.
  3. For TEAM's own moves: how often a legal move with fewer open lines existed, and the hazard carried by the
     moves played where one did (the avoidable part).
Reads saved files only (no request).
"""
import collections
import os
import sys

import chess

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from arena_blind_exposure import games_in, exposure, to_board  # noqa: E402

VALUE = {'p': 1, 'n': 3, 'b': 3, 'r': 5, 'q': 9, 'k': 0}


def lines_of(board, view, white):
    e = exposure(board, view, white)
    if e is None:
        return None
    _, straight, diagonal, knight = e
    theirs = lambda ch: sum(1 for c in board if c == (ch.lower() if white else ch.upper()))
    q, r, b = theirs('Q'), theirs('R'), theirs('B')
    return (straight if q + r else 0) + (diagonal if q + b else 0)


def material(board):
    w = sum(VALUE[c.lower()] for c in board if c.isupper())
    b = sum(VALUE[c] for c in board if c.islower())
    return w - b


def view_of(pyb, white):
    """The side's view of a python-chess board under this arena's rule: own men and the squares they can move to."""
    colour = chess.WHITE if white else chess.BLACK
    seen = set(pyb.pieces(chess.PAWN, colour)) | set()
    for s in chess.SQUARES:
        p = pyb.piece_at(s)
        if p and p.color == colour:
            seen.add(s)
    saved = pyb.turn
    pyb.turn = colour
    for m in pyb.pseudo_legal_moves:
        seen.add(m.to_square)
    pyb.turn = saved
    out = []
    for s in range(64):
        if s in seen:
            p = pyb.piece_at(s)
            out.append(p.symbol() if p else '-')
        else:
            out.append('?')
    return ''.join(out)


def text_of(pyb):
    return ''.join((pyb.piece_at(s).symbol() if pyb.piece_at(s) else '-') for s in range(64))


def main():
    team = sys.argv[1]
    ahead = collections.defaultdict(collections.Counter)
    ahead_king = collections.defaultdict(collections.Counter)
    ahead_quiet = collections.defaultdict(collections.Counter)
    ends = collections.Counter()
    level = {p: collections.defaultdict(lambda: [0, 0.]) for p in (40, 60, 80)}
    avoid = collections.Counter()
    played_vs_min = collections.Counter()
    ngames = 0
    check_view = collections.Counter()
    for g in games_in([a for a in sys.argv[2:] if os.path.isdir(a)]):
        frames = g['frames']
        ngames += 1
        res = g['result']
        n = len(frames)
        final = frames[-1]['board']
        blind_loser = None
        if g.get('reason') == 'King capturable' and res in ('1-0', '0-1'):
            loser = 'black' if res == '1-0' else 'white'
            lw = loser == 'white'
            ksq = final.find('K' if lw else 'k')
            if ksq >= 0 and loser in frames[-1]:
                att = list(to_board(final, not lw).attackers(chess.BLACK if lw else chess.WHITE, ksq))
                unseen = [a for a in att if frames[-1][loser][a] == '?']
                ends['king capturable'] += 1
                ends['by unseen men only'] += bool(att) and len(unseen) == len(att)
                ends['some attacker unseen'] += bool(unseen)
                if unseen:
                    blind_loser = loser
        ends[g.get('reason') or 'none'] += 1
        for colour in ('white', 'black'):
            white = colour == 'white'
            kch = 'K' if white else 'k'
            start = 0 if white else 1
            king_taken = final.find(kch) < 0
            ours = g[colour] == team
            for k in range(start, n - 1, 2):
                after = frames[k + 1]
                if k < 10 or colour not in after:
                    continue
                L = lines_of(after['board'], after[colour], white)
                if L is None:
                    continue
                # The arena ends a game when a side leaves its king capturable ("King capturable"): the last frame is
                # the loser's own move. Blind loss ahead: this side loses that way, to men it does not see, at its
                # next move or the one after (so the count is read before the attack stands).
                taken_soon = blind_loser == colour and (n - 1) - (k + 1) in (2, 4)
                moved_king = frames[k]['board'].find(kch) != after['board'].find(kch)
                if (n - 1) - (k + 1) >= 2 or blind_loser != colour:
                    kc = ahead_king[min(L, 4)] if moved_king else ahead_quiet[min(L, 4)]
                    kc['n'] += 1; kc['taken'] += taken_soon
                if ours and k + 1 < n:
                    before = frames[k]
                    pyb = to_board(before['board'], white)
                    best = None
                    for m in pyb.pseudo_legal_moves:
                        pyb.push(m)
                        t = text_of(pyb)
                        if t.find(kch) >= 0:
                            v = view_of(pyb, white)
                            l2 = lines_of(t, v, white)
                            if l2 is not None and (best is None or l2 < best):
                                best = l2
                        pyb.pop()
                    if best is not None:
                        # check of the home-made view against the replay's own view, on the move played
                        played_vs_min[(min(L, 3), min(best, 3))] += 1
                        blind = False
                        ksq = after['board'].find(kch)
                        pb = to_board(after['board'], not white)
                        blind = any(after[colour][a] == '?' for a in pb.attackers(chess.BLACK if white else chess.WHITE, ksq))
                        avoid['moves'] += 1
                        avoid['blind'] += blind
                        if best < L:
                            avoid['could_lower'] += 1; avoid['blind_could_lower'] += blind
                        if best == 0 and L > 0:
                            avoid['could_zero'] += 1; avoid['blind_could_zero'] += blind
            for ply in (40, 60, 80):
                if ply + 1 < n and abs(material(frames[ply]['board'])) <= 1:
                    # each side's count after its own latest move at or before this ply
                    kw = ply if ply % 2 == 0 else ply - 1
                    fw, fb = frames[kw + 1], frames[kw] if kw > 0 else frames[kw + 1]
                    if 'white' in fw and 'black' in fb:
                        lw = lines_of(fw['board'], fw['white'], True)
                        lb = lines_of(fb['board'], fb['black'], False)
                        if lw is not None and lb is not None:
                            d = max(-3, min(3, lb - lw))       # positive: White's king is the better sheltered
                            s = 1. if res == '1-0' else 0.5 if res == '1/2-1/2' else 0.
                            if colour == 'white':
                                level[ply][d][0] += 1; level[ply][d][1] += s
    print(f'{ngames} games')
    print('how games end:', dict(ends))
    print('1. open lines after a move (no attack standing yet) -> the game is lost to an unseen attacker at one of the next two own moves')
    for label, table in (('king moves', ahead_king), ('other moves', ahead_quiet)):
        for L in sorted(table):
            c = table[L]
            print(f"   {label:11s} {L}{'+' if L == 4 else ' '} lines  {c['n']:7d} moves   {100 * c['taken'] / max(1, c['n']):5.2f}%")
    print('2. material level (within 1): White score by (Black open lines - White open lines); positive = White better sheltered')
    for ply in (40, 60, 80):
        row = level[ply]
        parts = [f"{d:+d}: {100 * row[d][1] / row[d][0]:5.1f}% of {row[d][0]:4d}" for d in sorted(row) if row[d][0]]
        pos = [row[d] for d in row if d > 0]; neg = [row[d] for d in row if d < 0]
        better = sum(x[1] for x in pos) + sum(x[0] - x[1] for x in neg)
        total = sum(x[0] for x in pos) + sum(x[0] for x in neg)
        print(f"   ply {ply}: " + ' | '.join(parts))
        if total:
            print(f"            the better sheltered side scores {100 * better / total:5.1f}% of {total}")
    print(f"3. {team}: {avoid['moves']} moves, blind attack standing after {avoid['blind']}")
    if avoid['moves']:
        print(f"   a legal move with fewer open lines existed in {100 * avoid['could_lower'] / avoid['moves']:5.1f}% of moves, carrying {avoid['blind_could_lower']} of the {avoid['blind']} blind attacks")
        print(f"   a legal move with no open line existed (and the move played had some) in {100 * avoid['could_zero'] / avoid['moves']:5.1f}%, carrying {avoid['blind_could_zero']}")
        print('   played (rows) against least possible (columns), 3 = 3+:')
        for p in range(4):
            print('     ' + ' '.join(f"{played_vs_min[(p, q)]:6d}" for q in range(4)))


if __name__ == '__main__':
    main()

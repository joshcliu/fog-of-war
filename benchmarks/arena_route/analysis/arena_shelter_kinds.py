#!/usr/bin/env python3
"""Which definition of an open line at the king predicts a blind king loss best, from saved replays.

  python arena_shelter_kinds.py REPLAY_DIR [REPLAY_DIR ...]

For every move handed over at least two own moves before the end (so no attack stands yet): lines open by the
plain count (the opponent still owns a man that could use the line) split by whether such a man is out of the
side's sight at that moment, and the chance the game is lost to an unseen attacker at one of the next two own
moves. Also: the kind of man that takes the king in blind losses, and the distance of the first hidden square.
Reads saved files only (no request).
"""
import collections
import os
import sys

import chess

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from arena_blind_exposure import games_in, to_board, DIRS, JUMPS  # noqa: E402


def rays(board, view, white):
    """Per direction: distance of the first hidden square before a blocker, or 0 if the line is shut."""
    mine = (lambda c: c.isupper()) if white else (lambda c: c.islower())
    k = board.find('K' if white else 'k')
    if k < 0:
        return None
    pawn = 'P' if white else 'p'
    guarded = set()
    for s, c in enumerate(board):
        if c == pawn:
            f, r = s % 8, s // 8
            r2 = r + (1 if white else -1)
            if 0 <= r2 < 8:
                for f2 in (f - 1, f + 1):
                    if 0 <= f2 < 8:
                        guarded.add(r2 * 8 + f2)
    f0, r0 = k % 8, k // 8
    out = []
    for df, dr in DIRS:
        f, r, d, hit = f0 + df, r0 + dr, 1, 0
        while 0 <= f < 8 and 0 <= r < 8:
            s = r * 8 + f
            c = board[s]
            if c.isalpha() and mine(c):
                break
            if view[s] == '?' and s not in guarded:
                hit = d
                break
            if view[s].isalpha():
                break
            f, r, d = f + df, r + dr, d + 1
        out.append(hit)
    jumps = 0
    for df, dr in JUMPS:
        f, r = f0 + df, r0 + dr
        if 0 <= f < 8 and 0 <= r < 8:
            s = r * 8 + f
            if not (board[s].isalpha() and mine(board[s])) and view[s] == '?' and s not in guarded:
                jumps += 1
    return out, jumps


def main():
    table = collections.defaultdict(collections.Counter)
    kinds = collections.Counter()
    dist = collections.defaultdict(collections.Counter)
    jump = collections.defaultdict(collections.Counter)
    for g in games_in([a for a in sys.argv[1:] if os.path.isdir(a)]):
        frames = g['frames']
        n = len(frames)
        res = g['result']
        final = frames[-1]['board']
        blind_loser = None
        if g.get('reason') == 'King capturable' and res in ('1-0', '0-1'):
            loser = 'black' if res == '1-0' else 'white'
            lw = loser == 'white'
            ksq = final.find('K' if lw else 'k')
            if ksq >= 0 and loser in frames[-1]:
                pb = to_board(final, not lw)
                att = list(pb.attackers(chess.BLACK if lw else chess.WHITE, ksq))
                unseen = [a for a in att if frames[-1][loser][a] == '?']
                if unseen:
                    blind_loser = loser
                    for a in unseen:
                        kinds[pb.piece_at(a).symbol().lower()] += 1
        for colour in ('white', 'black'):
            white = colour == 'white'
            start = 0 if white else 1
            for k in range(start, n - 1, 2):
                after = frames[k + 1]
                left = (n - 1) - (k + 1)
                if k < 10 or colour not in after or (blind_loser == colour and left < 2):
                    continue
                rr = rays(after['board'], after[colour], white)
                if rr is None:
                    continue
                out, jumps = rr
                board, view = after['board'], after[colour]
                enemy = (lambda c: c.islower()) if white else (lambda c: c.isupper())
                alive = collections.Counter(c.lower() for c in board if c.isalpha() and enemy(c))
                seen = collections.Counter(c.lower() for s, c in enumerate(board) if c.isalpha() and enemy(c) and view[s] != '?')
                hidden = alive - seen
                straight = sum(1 for d in out[:4] if d)
                diagonal = sum(1 for d in out[4:] if d)
                plain = (straight if alive['q'] + alive['r'] else 0) + (diagonal if alive['q'] + alive['b'] else 0)
                live = (straight if hidden['q'] + hidden['r'] else 0) + (diagonal if hidden['q'] + hidden['b'] else 0)
                soon = blind_loser == colour and left in (2, 4)
                key = ('live %d' % min(live, 3)) if live else ('plain only %d' % min(plain, 3)) if plain else 'none'
                table[key]['n'] += 1; table[key]['soon'] += soon
                if live:
                    near = min(d for i, d in enumerate(out) if d and ((i < 4 and hidden['q'] + hidden['r']) or (i >= 4 and hidden['q'] + hidden['b'])))
                    dist[min(near, 5)]['n'] += 1; dist[min(near, 5)]['soon'] += soon
                j = min(jumps, 4) if hidden['n'] else -1
                jump[j]['n'] += 1; jump[j]['soon'] += soon
    print('blind king losses by the kind of the unseen attacker:', dict(kinds))
    print('open lines two own moves ahead of the end -> lost to an unseen attacker at one of the next two own moves')
    for key in sorted(table):
        c = table[key]
        print(f"   {key:14s} {c['n']:7d} moves   {100 * c['soon'] / c['n']:5.2f}%")
    print('with a live line: distance from the king of the nearest first hidden square')
    for d in sorted(dist):
        c = dist[d]
        print(f"   {d}{'+' if d == 5 else ' '}  {c['n']:7d} moves   {100 * c['soon'] / c['n']:5.2f}%")
    print('hidden knight squares (-1: no hidden enemy knight)')
    for d in sorted(jump):
        c = jump[d]
        print(f"   {d:2d}  {c['n']:7d} moves   {100 * c['soon'] / c['n']:5.2f}%")


if __name__ == '__main__':
    main()

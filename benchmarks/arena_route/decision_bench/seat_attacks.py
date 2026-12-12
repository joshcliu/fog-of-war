#!/usr/bin/env python3
"""On a bench of positions: how often the move chosen puts the enemy king under an unseen attack.

  python seat_attacks.py CASES.jsonl.gz RUN [RUN ...]        (run next to referee.py; GAME = the game's own move)

At each position, on the true board: a move "attacks unseen" if after it a man of the mover could take the
enemy king next move and the opponent cannot see that man, and no such attack stood before the move. A position
with at least one such legal move is an opportunity. Per run: opportunities, how often the chosen move was one,
and the share of all positions where the choice attacks unseen. Referee truth; for audit only.
"""
import collections
import gzip
import json
import sys

sys.path.insert(0, 'src')
import chess  # noqa: E402
from referee import FowBoard, fow_moves, observation  # noqa: E402


def unseen_attackers(board, us):
    king = board.king(not us)
    if king is None:
        return []
    saved = board.turn
    board.turn = us
    squares = {m.from_square for m in fow_moves(board) if m.to_square == king}
    board.turn = saved
    if not squares:
        return []
    view = observation(board, not us)
    return [s for s in squares if view[s] == '?']


def main():
    cases = {}
    for line in gzip.open(sys.argv[1], 'rt'):
        c = json.loads(line)
        cases[c['id']] = c
    runs = sys.argv[2:]
    choices = {}
    for run in runs:
        if run == 'GAME':
            choices[run] = {i: [c['recordedMove']] for i, c in cases.items()}
            continue
        d = collections.defaultdict(list)
        for line in open(run + '/rows.jsonl'):
            r = json.loads(line)
            if r.get('choice'):
                d[r['id']].append(r['choice'])
        choices[run] = d
    ids = [i for i in cases if all(choices[r].get(i) for r in runs)]
    out = {r: collections.Counter() for r in runs}
    opportunities = 0
    takes = {r: 0 for r in runs}
    for i in ids:
        c = cases[i]
        us = c['color'] == 'white'
        board = FowBoard(c['fen'])
        if board.king(not us) is None or board.king(us) is None:
            continue
        before = bool(unseen_attackers(board, us))
        attacking = set()
        winning = set()
        for m in list(fow_moves(board)):
            if m.to_square == board.king(not us):
                winning.add(m.uci())
                continue
            board.push(m)
            if not before and unseen_attackers(board, us):
                attacking.add(m.uci())
            board.pop()
        if attacking:
            opportunities += 1
        for r in runs:
            for ch in choices[r][i]:
                w = 1.0 / len(choices[r][i])
                out[r]['n'] += w
                if ch in winning:
                    out[r]['takes king'] += w
                if ch in attacking:
                    out[r]['attacks'] += w
                if attacking:
                    out[r]['had chance'] += w
                    if ch in attacking:
                        out[r]['took chance'] += w
    print(f'{sys.argv[1]}: {len(ids)} positions replayed by every run; an unseen attack on the enemy king was on offer in {opportunities}')
    for r in runs:
        o = out[r]
        n = max(1e-9, o['n'])
        print(f"  {r.rsplit('/', 1)[-1]:8s} choice attacks unseen in {100 * o['attacks'] / n:5.1f}% of positions ({o['attacks']:.0f});"
              f" took the chance in {100 * o['took chance'] / max(1e-9, o['had chance']):5.1f}% of {o['had chance']:.0f} opportunities;"
              f" took the king {o['takes king']:.0f} times")


main()

#!/usr/bin/env python3
"""Both sides of our arena games against the top teams, measured the same way on the true board.

  python arena_sides.py DIR [TOP_N]          (DIR as written by arena_fetch.py; needs python-chess)

For us and for the opponents, per game: how often the side to move found its king attacked and how often
it survived that turn (by whether it could see an attacker); kings lost without having been attacked (a
king step or another move that opened a line); how often a move left a man where the other side could win
two or more points by taking it (static exchange on the true board), whether the taker was in the mover's
view, and how often the other side took at once; and the attacks made on the enemy king that the enemy
could not see. Printed for us and for them, then by opponent. Last, from each side's move 16 on and with
its king not attacked: the share of the king's possible steps that lead onto a square attacked only by
men that side cannot see, and how often a king step it made landed on one (against stepping at random).
"""
import collections
import json
import os
import sys

import chess

VALUE = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 100}


def to_board(text, white_to_move):
    board = chess.Board(None)
    for i, c in enumerate(text):
        if c != '-':
            board.set_piece_at(i, chess.Piece.from_symbol(c))
    board.turn = chess.WHITE if white_to_move else chess.BLACK
    return board


def exchange(board, square, side):
    """Material `side` wins by starting captures on `square` (0 if it should not start), least valuable man first."""
    victim = board.piece_at(square)
    if victim is None:
        return 0
    attackers = board.attackers(side, square)
    if not attackers:
        return 0
    frm = min(attackers, key=lambda s: VALUE[board.piece_type_at(s)])
    gain = VALUE[victim.piece_type]
    mover = board.remove_piece_at(frm)
    board.set_piece_at(square, mover)
    reply = exchange(board, square, not side)
    board.set_piece_at(frm, mover)
    board.set_piece_at(square, victim)
    return max(0, gain - reply)


def hanging(board, side):
    """Squares of `side`'s men (not the king) on which the other side wins two or more points, with the amount."""
    out = {}
    for square, piece in board.piece_map().items():
        if piece.color == side and piece.piece_type != chess.KING:
            victim = board.piece_at(square)
            takers = board.attackers(not side, square)
            if not takers:
                continue
            frm = min(takers, key=lambda s: VALUE[board.piece_type_at(s)])
            mover = board.remove_piece_at(frm)
            board.set_piece_at(square, mover)
            reply = exchange(board, square, side)
            board.set_piece_at(frm, mover)
            board.set_piece_at(square, victim)
            win = VALUE[victim.piece_type] - reply
            if win >= 2:
                out[square] = (win, frm)
    return out


def king_steps(board, side, view):
    """Steps the unattacked king of `side` could make, and those onto squares attacked only by men outside `view`."""
    king = board.king(side)
    steps, secret = [], set()
    for move in board.pseudo_legal_moves:
        if move.from_square != king or abs(chess.square_file(move.to_square) - chess.square_file(king)) > 1:
            continue
        steps.append(move.to_square)
        board.push(move)
        attackers = list(board.attackers(not side, move.to_square))
        board.pop()
        if attackers and not any(view[a] != '?' for a in attackers):
            secret.add(move.to_square)
    return steps, secret


def sides(game, row):
    frames = game['frames']
    if isinstance(frames, str):
        frames = json.loads(frames)
    white = row['color'] == 'white'
    n = len(frames) - 1
    stats = {True: collections.Counter(), False: collections.Counter()}       # True = us
    for i in range(1, n + 1):
        mover_white = i % 2 == 1
        ours = mover_white == white
        s = stats[ours]
        side = chess.WHITE if mover_white else chess.BLACK
        name = 'white' if mover_white else 'black'
        before = to_board(frames[i - 1]['board'], mover_white)
        after = to_board(frames[i]['board'], not mover_white)
        view = frames[i - 1][name]
        move = frames[i]['move']
        frm, to = chess.parse_square(move[:2]), chess.parse_square(move[2:4])
        s['moves'] += 1
        king = before.king(side)
        attackers = list(before.attackers(not side, king)) if king is not None else []
        king_after = after.king(side)
        lost = king_after is not None and after.is_attacked_by(not side, king_after)
        if king is not None and not attackers and (i + 1) // 2 > 15:
            steps, secret = king_steps(before, side, view)
            s['steps open to the unattacked king'] += len(steps)
            s['steps onto a secretly attacked square'] += len(secret)
            if frm == king and to in steps:
                s['king steps made'] += 1
                s['king steps made onto a secretly attacked square'] += to in secret
                s['the same if the step were picked at random'] += len(secret) / len(steps)
        if attackers:
            seen = any(view[a] != '?' for a in attackers)
            s['king attacked' + (', attacker seen' if seen else ', attacker unseen')] += 1
            s['king attacked' + (', attacker seen' if seen else ', attacker unseen') + ': survived'] += not lost
            stats[not ours]['attacks made on the enemy king' + ('' if seen else ' that it could not see')] += 1
        elif lost:
            s['king lost unattacked: ' + ('king step' if frm == king else 'other move')] += 1
        if lost:
            s['king lost'] += 1
            continue
        was = hanging(before, side)
        now = hanging(after, side)
        fresh = {sq: v for sq, v in now.items() if sq == to or sq not in was}
        if fresh:
            square, (win, taker) = max(fresh.items(), key=lambda kv: kv[1][0])
            seen = view[taker] != '?' and frames[i - 1]['board'][taker] == frames[i]['board'][taker]
            kind = 'moved man' if square == to else 'other man'
            s['left a man en prise'] += 1
            s['left a man en prise: taker ' + ('seen' if seen else 'unseen')] += 1
            s['left a man en prise: ' + kind] += 1
            s['points en prise'] += win
            if i + 1 <= n:
                reply = frames[i + 1]['move']
                took = chess.parse_square(reply[2:4]) == square
                s['left a man en prise: taken at once'] += took
                s['left a man en prise, taker ' + ('seen' if seen else 'unseen') + ': taken at once'] += took
        stale = {sq: v for sq, v in now.items() if sq in was and sq != to}
        if stale:
            s['kept a man en prise'] += 1
    return stats, n


def main():
    folder = sys.argv[1]
    top = int(sys.argv[2]) if len(sys.argv) > 2 else 10
    meta = json.load(open(folder + '/meta.json'))
    rows = [g for g in meta['games'] if g['opponentRank'] <= top and os.path.exists(f"{folder}/games/{g['id']}.json")]
    total = {True: collections.Counter(), False: collections.Counter()}
    by_opponent = collections.defaultdict(lambda: {True: collections.Counter(), False: collections.Counter(), 'games': 0})
    for row in rows:
        stats, n = sides(json.load(open(f"{folder}/games/{row['id']}.json")), row)
        for who in (True, False):
            total[who].update(stats[who])
            by_opponent[(row['opponentRank'], row['opponent'])][who].update(stats[who])
        by_opponent[(row['opponentRank'], row['opponent'])]['games'] += 1
    games = len(rows)
    keys = ['moves', 'king attacked, attacker seen', 'king attacked, attacker seen: survived', 'king attacked, attacker unseen', 'king attacked, attacker unseen: survived',
            'king lost unattacked: king step', 'king lost unattacked: other move', 'king lost', 'attacks made on the enemy king', 'attacks made on the enemy king that it could not see',
            'left a man en prise', 'left a man en prise: taker seen', 'left a man en prise: taker unseen', 'left a man en prise: moved man', 'left a man en prise: other man',
            'points en prise', 'left a man en prise: taken at once', 'left a man en prise, taker seen: taken at once', 'left a man en prise, taker unseen: taken at once', 'kept a man en prise']
    print(f'{games} games against teams ranked {top} or better; per game for us and for them')
    for key in keys:
        print(f'   {key:58s} {total[True][key] / games:7.2f} {total[False][key] / games:7.2f}')
    print('from move 16 on, king not attacked:')
    for who, label in ((True, 'us'), (False, 'them')):
        s = total[who]
        made = max(s['king steps made'], 1)
        print(f"   {label:5s} possible king steps secretly attacked {s['steps onto a secretly attacked square'] / max(s['steps open to the unattacked king'], 1):.1%}; "
              f"king steps made {s['king steps made']}, onto a secretly attacked square {s['king steps made onto a secretly attacked square']} "
              f"({s['king steps made onto a secretly attacked square'] / made:.1%}; stepping at random {s['the same if the step were picked at random'] / made:.1%})")
    print('by opponent (games; a man left en prise per game us / them; taken at once us / them; king attacks faced unseen us / them; survived us / them)')
    for (rank, name), d in sorted(by_opponent.items()):
        g = d['games']
        a, b = d[True], d[False]
        k = 'king attacked, attacker unseen'
        print(f"   {rank:2d} {name:20s} {g:2d}  {a['left a man en prise'] / g:5.2f} {b['left a man en prise'] / g:5.2f}   "
              f"{a['left a man en prise: taken at once'] / max(a['left a man en prise'], 1):4.0%} {b['left a man en prise: taken at once'] / max(b['left a man en prise'], 1):4.0%}   "
              f"{a[k] / g:5.2f} {b[k] / g:5.2f}   {a[k + ': survived'] / max(a[k], 1):4.0%} {b[k + ': survived'] / max(b[k], 1):4.0%}")


if __name__ == '__main__':
    main()

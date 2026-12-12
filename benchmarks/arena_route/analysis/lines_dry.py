#!/usr/bin/env python3
"""Dry run of a scripted opening line against a fixed order of replies, with the views the referee would send.

  python lines_dry.py PLAYER.py LINE "REPLY REPLY ..." [more reply orders ...]

LINE is a White line (the replies are Black's moves) or, with a leading "b:", a Black line (the replies are
White's, the first of them played before our first move). The class OpeningLines is taken from PLAYER.py without
running the rest of the file. For each order: our scripted moves, where the line ended, whether the opponent could
have taken our king or queen at any point while the line was playing, and whether we could take the king at the end.
A view shows our own men, every square one of our men can move to (so a pawn's diagonal only when an enemy man
stands there, its step squares only when free), and "?" elsewhere. A reply "x|y" plays x if it is possible, else y.
"""
import os
import sys

import chess


def view(board, color):
    b = board.copy(stack=False)
    b.turn = color
    seen = {m.to_square for m in b.pseudo_legal_moves}
    out = []
    for sq in range(64):
        piece = board.piece_at(sq)
        if piece and piece.color == color:
            out.append(piece.symbol())
        elif sq in seen:
            out.append(piece.symbol() if piece else '-')
        else:
            out.append('?')
    return ''.join(out)


def takers(board, color, kind):
    """Moves of the side to move (the opponent) that take our piece of this kind."""
    return [m.uci() for m in board.pseudo_legal_moves
            if (p := board.piece_at(m.to_square)) and p.color == color and p.piece_type == kind]


def load(path):
    src = open(path).read()
    start = src.index("FILES = 'abcdefgh'")
    end = src.index('\ndef ', src.index('class OpeningLines'))
    space = {'os': os}
    exec(src[start:end], space)
    return space['OpeningLines']


def run(cls, line, replies):
    white = not line.startswith('b:')
    name = line.split(':')[-1]
    os.environ['FOW_LINE_WHITE' if white else 'FOW_LINE_BLACK'] = name
    us = chess.WHITE if white else chess.BLACK
    lines = cls('white' if white else 'black', 1)
    board = chess.Board()
    replies = list(replies)
    notes, last, played = [], None, []
    if not white:
        board.push(chess.Move.from_uci(replies.pop(0)))
    while True:
        now = view(board, us)
        move = lines.propose([now] if last is None else [last, now])
        if move is None:
            notes.append('line ended')
            break
        if chess.Move.from_uci(move) not in board.pseudo_legal_moves:
            notes.append(f'ILLEGAL scripted move {move}')
            break
        lines.played(move)
        board.push(chess.Move.from_uci(move))
        played.append(move)
        last = view(board, us)
        if takers(board, us, chess.KING):
            notes.append(f'KING LOST after {move}: {takers(board, us, chess.KING)}')
            break
        hit = takers(board, us, chess.QUEEN)
        if hit:
            notes.append(f'queen can be taken after {move}: {hit}')
        if not replies:
            notes.append('replies used up')
            break
        reply = next((r for r in replies.pop(0).split('|') if chess.Move.from_uci(r) in board.pseudo_legal_moves), None)
        if reply is None:
            notes.append('reply not possible')
            break
        board.push(chess.Move.from_uci(reply))
        played.append(reply)
        if takers(board, not us, chess.KING):
            notes.append(f'WE TAKE THE KING after {reply}')
            break
    print(f'{line:5s} | {" ".join(played):70s} | {"; ".join(notes)}')


def main():
    cls = load(sys.argv[1])
    for order in sys.argv[3:]:
        for line in sys.argv[2].split(','):
            run(cls, line, order.split())


if __name__ == '__main__':
    main()

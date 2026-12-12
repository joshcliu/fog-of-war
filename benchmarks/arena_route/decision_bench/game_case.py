#!/usr/bin/env python3
"""A replay case from one game given as a move list (standard notation), for the replay harness.

The observations are rebuilt with the referee's own rules, so nothing but the moves is needed.
The case replays one side's private history up to its last move and asks the bot for that move;
`safe` lists the moves that do not leave its king capturable there. Clocks are not in a move list,
so each turn's bank follows the schedule v9 and v10 use ((bank - 30) / 20 s a move, at most 8,
plus 2 s back), which is close to what they have left at each move.

  python game_case.py ID COLOR COPIES "1. Nf3 d5 2. ..." > cases.jsonl

Run next to referee.py (adds `src` to the import path).
"""
import json
import re
import sys

sys.path.insert(0, 'src')
from referee import FowBoard, fow_moves, observation  # noqa: E402


def read(board, token):
    """A move in standard notation. A move that leaves the king capturable is legal here, so fall back to the rules' own move list."""
    try:
        return board.parse_san(token)
    except ValueError:
        import chess
        text = token.rstrip('+#!?')
        if text in ('O-O', 'O-O-O'):
            found = [m for m in fow_moves(board) if board.is_castling(m) and (chess.square_file(m.to_square) == 6) == (text == 'O-O')]
        else:
            promotion = chess.PIECE_SYMBOLS.index(text[-1].lower()) if '=' in text else None
            body = text.split('=')[0].replace('x', '')
            piece = chess.PIECE_SYMBOLS.index(body[0].lower()) if body[0] in 'NBRQK' else chess.PAWN
            body = body[1:] if body[0] in 'NBRQK' else body
            target, hint = chess.parse_square(body[-2:]), body[:-2]
            found = [m for m in fow_moves(board) if m.to_square == target and board.piece_type_at(m.from_square) == piece and m.promotion == promotion
                     and all(c in chess.square_name(m.from_square) for c in hint)]
        if len(found) != 1:
            raise
        return found[0]


def main():
    name, color, copies, text = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4]
    side = color == 'white'
    board = FowBoard()
    moves, views, fens = [], [(observation(board, True), observation(board, False))], [board.fen()]
    for token in re.sub(r'\d+\.', ' ', text).split():
        move = read(board, token)
        moves.append(move.uci())
        board.push(move)
        views.append((observation(board, True), observation(board, False)))
        fens.append(board.fen())
    index = 0 if side else 1
    last = len(moves) - 1
    if last % 2 != index:
        last -= 1
    turns, truths, bank = [], [], 180.
    for k in range(index, last + 1, 2):
        mine = [v[0 if side else 1] for v in views]
        turns.append(dict(views=[mine[k]] if k == 0 else [mine[k - 1], mine[k]], bank=round(bank, 1), move=moves[k]))
        truths.append(fens[k])
        bank = bank - min(8., max(1., (bank - 30.) / 20.)) - .5 + 2.
    board = FowBoard(fens[last])
    safe, legal = [], 0
    for move in fow_moves(board):
        legal += 1
        board.push(move)
        king = board.king(side)
        if king is not None and not board.is_attacked_by(not side, king):
            safe.append(move.uci())
        board.pop()
    for copy in range(copies):
        print(json.dumps(dict(id=f'{name}-{copy}', set='labeled', arenaId=name, ply=last, color=color, turns=turns, truths=truths,
                              safe=safe, legal=legal, recordedMove=moves[last], fen=fens[last])))
    print(f'{len(moves)} plies; decision at ply {last}: played {moves[last]}; {len(safe)} of {legal} moves keep the king; position {fens[last]}', file=sys.stderr)


if __name__ == '__main__':
    main()

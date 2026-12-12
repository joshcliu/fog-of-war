#!/usr/bin/env python3
"""Replay cases for an opening trap: a line of moves after which the side to move must parry an attack on its king.

  python trap_cases.py COPIES "c2c3 d7d5 d1a4" ["d2d4 e7e6 c2c4 f8b4" ...] > cases.jsonl      (summary on stderr)

Each line is played from the start position; the side to move after it is the bot under test, which is shown its
own private history (its own moves of the line are fed back as played) and asked for its next move. `safe` lists
the moves after which the other side cannot capture the king at once. Format as walkin_cases.py. Run next to
referee.py.
"""
import json
import sys

sys.path.insert(0, 'src')
import chess  # noqa: E402
from referee import FowBoard, fow_moves, make_frame  # noqa: E402


def main():
    copies = int(sys.argv[1])
    for number, line in enumerate(sys.argv[2:]):
        moves = line.split()
        board = FowBoard()
        frames, fens = [make_frame(board, [180., 180.])], [board.fen(en_passant='fen')]
        for uci in moves:
            board.push(board.parse_uci(uci))
            frames.append(make_frame(board, [180., 180.], uci))
            fens.append(board.fen(en_passant='fen'))
        decision = len(moves)
        color = 'white' if decision % 2 == 0 else 'black'
        index = 0 if color == 'white' else 1
        safe, unsafe = [], []
        for move in fow_moves(board):
            after = board.copy(stack=False)
            after.push(move)
            king = after.king(not after.turn)
            falls = king is None or any(reply.to_square == king for reply in fow_moves(after))
            (unsafe if falls else safe).append(move.uci())
        recorded = unsafe[0] if unsafe else safe[0]   # a line with no losing reply is replayed for the choice alone
        turns, truths = [], []
        for k in range(index, decision + 1, 2):
            views = [frames[k][color]] if k == 0 else [frames[k - 1][color], frames[k][color]]
            turns.append(dict(views=views, bank=round(180. - 6. * (k // 2), 3), move=moves[k] if k < decision else recorded))
            truths.append(fens[k])
        name = '-'.join(moves)
        print(f'{name}: {color} to move, {len(safe)} safe of {len(safe) + len(unsafe)}: {" ".join(safe)}', file=sys.stderr)
        for copy in range(copies):
            print(json.dumps(dict(id=f'trap{number}-{name}-{copy}', set='trap', arenaId=name, ply=decision, color=color, turns=turns, truths=truths,
                                  safe=safe, legal=len(safe) + len(unsafe), recordedMove=recorded, fen=fens[decision], line=line)))


if __name__ == '__main__':
    main()

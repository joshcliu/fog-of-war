#!/usr/bin/env python3
"""A replay case from one saved arena game (the public replay JSON), for the replay harness.

Unlike game_case.py this uses what the arena recorded: the views the named team was sent and its
clock before each of its moves. The case replays that team's private history up to one of its moves
(default: its last) and asks the bot for that move; `safe` lists the moves that do not leave its king
capturable there.

  python arena_case.py GAME.json[.gz] TEAM COPIES [PLY [PREFIX]] > cases.jsonl

PLY is the index of the team's move to ask for (0 = White's first move); a negative PLY counts back
from the team's last move (-1 = the one before it). PREFIX is put before the case ids (games of our own
studies share ids across runs; there TEAM is the arm's name). Run next to referee.py (adds `src` to the
import path).
"""
import gzip
import json
import sys

sys.path.insert(0, 'src')
from referee import FowBoard, fow_moves  # noqa: E402


def main():
    game = json.load(gzip.open(sys.argv[1], 'rt') if sys.argv[1].endswith('.gz') else open(sys.argv[1]))
    team, copies = sys.argv[2], int(sys.argv[3])
    frames = game['frames']
    if isinstance(frames, str):
        frames = json.loads(frames)
    color = 'white' if game['white'] == team else 'black'
    side, index = color == 'white', 0 if color == 'white' else 1
    moves = [frame['move'] for frame in frames[1:]]
    board, fens = FowBoard(), []
    fens.append(board.fen(en_passant='fen'))
    for uci in moves:
        board.push(board.parse_uci(uci))
        fens.append(board.fen(en_passant='fen'))
    own = list(range(index, len(moves), 2))
    last = own[-1]
    prefix = sys.argv[5] if len(sys.argv) > 5 else ''
    if len(sys.argv) > 4:
        ply = int(sys.argv[4])
        last = own[ply - 1] if ply < 0 else ply
        if last % 2 != index:
            raise SystemExit(f'ply {last} is not a move of {team}')
    turns, truths = [], []
    for k in range(index, last + 1, 2):
        views = [frames[k][color]] if k == 0 else [frames[k - 1][color], frames[k][color]]
        turns.append(dict(views=views, bank=round(frames[k]['clocks'][index], 3), move=moves[k]))
        truths.append(fens[k])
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
        print(json.dumps(dict(id=f"{prefix}{game['id']}-{last}-{copy}", set='labeled', arenaId=game['id'], ply=last, color=color, turns=turns, truths=truths,
                              safe=safe, legal=legal, recordedMove=moves[last], fen=fens[last])))
    print(f"{game['id']}: {len(moves)} plies; decision at ply {last}: played {moves[last]}; {len(safe)} of {legal} moves keep the king; position {fens[last]}", file=sys.stderr)


if __name__ == '__main__':
    main()

#!/usr/bin/env python3
"""Replay cases from arena games lost by walking into an unseen attack: the loser's last decision.

  python walkin_cases.py GAMES.jsonl.gz COPIES [LIMIT [MAX_WINNER_RANK [MIN_LEAD]]] > cases.jsonl

GAMES.jsonl.gz as packed by analysis/arena_fetch_field.py. A game is taken when it ended with a king left
capturable, the loser's king was not attacked before its last move (so the move itself, a king step or a
move that opened a line, lost the game), that move was at least the loser's 16th, the winner is ranked
MAX_WINNER_RANK (20) or better and the loser was no more than -MIN_LEAD (default -5) points behind.
Each case replays the loser's private history up to that move and asks our bot for it (as arena_case.py);
the share of unsafe replies says how often we would have walked in as well. Games are taken in file order
(best-ranked teams first), at most LIMIT (all). The summary goes to stderr. Run next to referee.py.
"""
import gzip
import json
import sys

sys.path.insert(0, 'src')
import chess  # noqa: E402
from referee import FowBoard, fow_moves  # noqa: E402

VALUE = {'p': 1, 'n': 3, 'b': 3, 'r': 5, 'q': 9}


def to_board(text, white_to_move):
    board = chess.Board(None)
    for i, c in enumerate(text):
        if c != '-':
            board.set_piece_at(i, chess.Piece.from_symbol(c))
    board.turn = chess.WHITE if white_to_move else chess.BLACK
    return board


def main():
    copies = int(sys.argv[2])
    limit = int(sys.argv[3]) if len(sys.argv) > 3 else 10 ** 9
    max_rank = int(sys.argv[4]) if len(sys.argv) > 4 else 20
    min_lead = int(sys.argv[5]) if len(sys.argv) > 5 else -5
    taken = seen = 0
    kinds = {'king step': 0, 'other move': 0}
    for line in gzip.open(sys.argv[1], 'rt'):
        game = json.loads(line)
        seen += 1
        if taken >= limit or game.get('reason') != 'King capturable' or game['result'] not in ('1-0', '0-1'):
            continue
        frames = game['frames']
        moves = [f['move'] for f in frames[1:]]
        last = len(moves) - 1
        loser_white = game['result'] == '0-1'
        if (last % 2 == 0) != loser_white or last // 2 + 1 < 16:
            continue
        color = 'white' if loser_white else 'black'
        other = 'black' if loser_white else 'white'
        if game['players'][other].get('rank', 99) > max_rank:
            continue
        side = chess.WHITE if loser_white else chess.BLACK
        before = to_board(frames[last]['board'], loser_white)
        king = before.king(side)
        if king is None or before.is_attacked_by(not side, king):
            continue
        lead = sum(VALUE.get(c.lower(), 0) * (1 if c.isupper() else -1) for c in frames[last]['board'] if c != '-') * (1 if loser_white else -1)
        if lead < min_lead:
            continue
        board, fens = FowBoard(), []
        fens.append(board.fen(en_passant='fen'))
        for uci in moves:
            board.push(board.parse_uci(uci))
            fens.append(board.fen(en_passant='fen'))
        index = 0 if loser_white else 1
        turns, truths = [], []
        for k in range(index, last + 1, 2):
            views = [frames[k][color]] if k == 0 else [frames[k - 1][color], frames[k][color]]
            turns.append(dict(views=views, bank=round(frames[k]['clocks'][index], 3), move=moves[k]))
            truths.append(fens[k])
        position = FowBoard(fens[last])
        safe, legal = [], 0
        for move in fow_moves(position):
            legal += 1
            position.push(move)
            k = position.king(side)
            if k is not None and not position.is_attacked_by(not side, k):
                safe.append(move.uci())
            position.pop()
        kind = 'king step' if chess.parse_square(moves[last][:2]) == king else 'other move'
        kinds[kind] += 1
        taken += 1
        for copy in range(copies):
            print(json.dumps(dict(id=f"{game['id']}-{last}-{copy}", set='walkin', arenaId=game['id'], ply=last, color=color, turns=turns, truths=truths, safe=safe, legal=legal,
                                  recordedMove=moves[last], fen=fens[last], lead=lead, kind=kind, loser=game['players'][color]['name'], winner=game['players'][other]['name'],
                                  winnerRank=game['players'][other].get('rank', 0))))
    print(f'{seen} games read, {taken} cases: {kinds}', file=sys.stderr)


if __name__ == '__main__':
    main()

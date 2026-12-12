#!/usr/bin/env python3
"""Where material is won and lost in arena games.

Every capture starts an exchange on one square (the capture plus any immediate recaptures on
the same square). The exchange is charged to the side that lost the first piece, with its net
result in pawns, and classified by what that side knew when it made its previous move:

  walked in / stood     the previous move made the capture possible, or it was possible before
  seen / unseen         the capturing piece was visible to the victim at that decision or not

  .venv/bin/python material_flow.py data/quality-games-2026-11-23 [NAME ...]

Run from the main checkout (needs vendor/mit-starter/referee.py and python-chess).
"""
import collections
import gzip
import json
from pathlib import Path
import sys

import chess

sys.path.insert(0, str(Path.cwd() / 'vendor' / 'mit-starter'))
from referee import FowBoard  # noqa: E402

FILES = ('arena-top30-v4plus.jsonl.gz', 'arena-top30-earlier.jsonl.gz')
VALUE = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 0}
PHASES = ((0, 30, 'plies 0-29'), (30, 60, 'plies 30-59'), (60, 100, 'plies 60-99'), (100, 10 ** 6, 'plies 100+'))


def phase(ply):
    return next(label for low, high, label in PHASES if low <= ply < high)


def exchanges(game):
    """Yield one record per exchange and the material balance (white minus black) by ply."""
    moves, frames = game['moves'], game['frames']
    board = FowBoard()
    boards, captures = [], []          # captures[ply] = (square, value captured, value of capturer) or None
    balance = [0]
    for uci in moves:
        boards.append(board.copy(stack=False))
        move = board.parse_uci(uci)
        record = None
        if board.is_capture(move):
            square = move.to_square
            victim = board.piece_at(square)
            if victim is None:      # en passant
                square = chess.square(chess.square_file(move.to_square), chess.square_rank(move.from_square))
                victim = board.piece_at(square)
            record = (move.to_square, VALUE[victim.piece_type], VALUE[board.piece_at(move.from_square).piece_type], move)
        captures.append(record)
        gain = record[1] if record else 0
        if move.promotion:
            gain += VALUE[move.promotion] - 1
        balance.append(balance[-1] + (gain if board.turn else -gain))
        board.push(move)
    out, ply = [], 0
    while ply < len(moves):
        if not captures[ply]:
            ply += 1
            continue
        square, lost, _, move = captures[ply]
        taker = boards[ply].turn
        net, sign, end = -lost, 1, ply + 1
        while end < len(moves) and captures[end] and captures[end][0] == square:
            net += sign * captures[end][1]
            sign, end = -sign, end + 1
        victim_side = 'black' if taker else 'white'
        item = dict(ply=ply, net=net, first=lost, length=end - ply, victim=not taker)
        if ply >= 1:
            before = boards[ply - 1]            # position at the victim's previous decision
            view, truth = frames[ply - 1][victim_side], frames[ply - 1]['board']
            item['seen'] = view[move.from_square] == truth[move.from_square]
            piece = before.piece_at(move.from_square)
            target = before.piece_at(square)
            item['stood'] = bool(piece and piece.color == taker and target and target.color != taker
                                 and square in before.attacks(move.from_square)
                                 and (piece.piece_type != chess.PAWN or chess.square_file(square) != chess.square_file(move.from_square)))
        out.append(item)
        ply = end
    return out, balance


def main():
    corpus = Path(sys.argv[1])
    names = sys.argv[2:] or ['Fogitos', 'Greek Gift']
    lost = collections.defaultdict(lambda: collections.defaultdict(float))     # bot -> (kind, phase) -> pawns lost net
    count = collections.defaultdict(lambda: collections.defaultdict(int))
    played, lead = collections.Counter(), collections.defaultdict(lambda: collections.defaultdict(list))
    groups = {}
    for name in FILES:
        with gzip.open(corpus / name, 'rt') as handle:
            for line in handle:
                game = json.loads(line)
                events, balance = exchanges(game)
                players = game['players']
                for side in ('white', 'black'):
                    p = players[side]
                    keys = [p['name'], 'all bots']
                    if p['name'] == 'Fogitos' and p['version'] >= 7:
                        keys.append('Fogitos v7+')
                    if p['name'] != 'Greek Gift':
                        keys.append('all but Greek Gift')
                    groups[side] = keys
                    for key in keys:
                        played[key] += 1
                        for at in (20, 40, 60, 80):
                            if len(balance) > at:
                                lead[key][at].append(balance[at] if side == 'white' else -balance[at])
                for e in events:
                    victim = 'white' if e['victim'] else 'black'
                    taker = 'black' if e['victim'] else 'white'
                    if 'seen' not in e:
                        continue
                    kind = ('stood' if e['stood'] else 'walked in') + ', ' + ('seen' if e['seen'] else 'unseen')
                    for key in groups[victim]:
                        if e['net'] < 0:
                            lost[key][(kind, phase(e['ply']))] -= e['net']
                            count[key][(kind, phase(e['ply']))] += 1
                        elif e['net'] > 0:
                            lost[key][('own sacrifice paid back', phase(e['ply']))] -= e['net']
                    for key in groups[taker]:
                        if e['net'] < 0:
                            lost[key][('WON: ' + kind, phase(e['ply']))] -= e['net']
    kinds = ['walked in, seen', 'walked in, unseen', 'stood, seen', 'stood, unseen']
    for key in names + ['Fogitos v7+', 'all but Greek Gift']:
        games = played[key]
        if not games:
            continue
        print(f'\n{key}: {games} games')
        print('  mean material lead at ply ' + ', '.join(
            f'{at}: {sum(lead[key][at]) / max(len(lead[key][at]), 1):+.2f}' for at in (20, 40, 60, 80))
            + ' | three or more ahead at ply 40: '
            + f"{100 * sum(x >= 3 for x in lead[key][40]) / max(len(lead[key][40]), 1):.0f}%, three or more behind: "
            + f"{100 * sum(x <= -3 for x in lead[key][40]) / max(len(lead[key][40]), 1):.0f}%")
        print(f"  {'pawns per game':22s}" + ''.join(f'{label:>14s}' for _, _, label in PHASES) + f"{'all':>10s}")
        for prefix, title in (('', 'LOST by'), ('WON: ', 'WON by')):
            total_row = [0.] * len(PHASES)
            for kind in kinds:
                row = [lost[key][(prefix + kind, label)] / games for _, _, label in PHASES]
                total_row = [a + b for a, b in zip(total_row, row)]
                print(f'  {title + " " + kind:28s}' + ''.join(f'{x:8.2f}      ' for x in row) + f'{sum(row):8.2f}')
            print(f'  {title + " total":28s}' + ''.join(f'{x:8.2f}      ' for x in total_row) + f'{sum(total_row):8.2f}')


if __name__ == '__main__':
    main()

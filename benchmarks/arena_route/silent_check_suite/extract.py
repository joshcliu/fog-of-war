#!/usr/bin/env python3
"""Build test cases from arena games: a defender's private history up to an unseen king attack.

Each case holds what the defender received before every one of its own moves (observations
and clock), the moves it actually played, and which replies at the decision keep its king
safe on the true board. A bot is tested by replaying the history and asking for its move.

  .venv/bin/python benchmarks/arena_route/silent_check_suite/extract.py \
      data/quality-games-2026-11-23 results/arena-route/silent-check-cases-v1.jsonl.gz
"""
import gzip
import json
from pathlib import Path
import random
import sys

import chess

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'vendor' / 'mit-starter'))
from referee import FowBoard, fow_moves  # noqa: E402

FILES = ('arena-top30-v4plus.jsonl.gz', 'arena-top30-earlier.jsonl.gz')
VALUE = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 0}
FIELD_SAMPLE, MAX_PLY, SEED = 600, 140, 20261127


def material(board, color):
    return sum(VALUE[p.piece_type] for p in board.piece_map().values() if p.color == color)


def events(game):
    """Yield (ply, board, attackers, safe moves) wherever the side to move faces an unseen king attack."""
    frames, moves = game['frames'], game['moves']
    board = FowBoard()
    for ply, uci in enumerate(moves):
        defender = board.turn
        king = board.king(defender)
        attackers = list(board.attackers(not defender, king)) if king is not None else []
        if attackers:
            view = frames[ply]['white' if defender else 'black']
            truth = frames[ply]['board']
            if not any(view[s] == truth[s] for s in attackers):
                legal = fow_moves(board)
                safe = []
                for move in legal:
                    board.push(move)
                    square = board.king(defender)
                    if square is not None and not board.is_attacked_by(not defender, square):
                        safe.append(move.uci())
                    board.pop()
                yield ply, board, attackers, safe, len(legal)
        board.push(board.parse_uci(uci))


def case(game, ply, board, attackers, safe, legal, label):
    frames, moves = game['frames'], game['moves']
    defender = board.turn
    side = 'white' if defender else 'black'
    index = 0 if defender else 1
    turns = []
    for k in range(index, ply + 1, 2):
        views = [frames[k][side]] if k == 0 else [frames[k - 1][side], frames[k][side]]
        turns.append(dict(views=views, bank=frames[k]['clocks'][index], move=moves[k]))
    lost = (ply == len(moves) - 1 and game['reason'] == 'King capturable'
            and (game['result'] == '1-0') != defender)
    players = game['players']
    return dict(
        id=f"{game['arenaId']}-{ply}", set=label, arenaId=game['arenaId'], ply=ply, color=side,
        defender=dict(name=players[side]['name'], version=players[side]['version']),
        attacker={k: players['black' if defender else 'white'][k] for k in ('name', 'version')},
        turns=turns, safe=safe, legal=legal, recordedMove=moves[ply], recordedLost=lost,
        materialBalance=material(board, defender) - material(board, not defender),
        attackers=[dict(square=chess.square_name(s), piece=board.piece_at(s).symbol().lower()) for s in attackers],
        fen=board.fen())


def main():
    corpus, output = Path(sys.argv[1]), Path(sys.argv[2])
    fogitos, field = [], []
    for name in FILES:
        with gzip.open(corpus / name, 'rt') as handle:
            for line in handle:
                game = json.loads(line)
                found = []
                for ply, board, attackers, safe, legal in events(game):
                    if not safe or ply > MAX_PLY:
                        continue
                    side = 'white' if board.turn else 'black'
                    player = game['players'][side]
                    if player['name'] == 'Fogitos':
                        if player['version'] >= 5:
                            fogitos.append(case(game, ply, board, attackers, safe, legal, 'fogitos'))
                    else:
                        found.append(case(game, ply, board, attackers, safe, legal, 'field'))
                if found:
                    field.append(found)
    rng = random.Random(SEED)
    rng.shuffle(field)
    sample = [rng.choice(found) for found in field[:FIELD_SAMPLE]]
    output.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(output, 'wt') as handle:
        for item in fogitos + sample:
            handle.write(json.dumps(item) + '\n')
    for label, items in (('fogitos', fogitos), ('field', sample)):
        lost = sum(c['recordedLost'] for c in items)
        turns = sorted(len(c['turns']) for c in items)
        print(f"{label}: {len(items)} cases, original defender lost at once in {lost} "
              f"({100 * lost / max(1, len(items)):.1f}%), median own turns {turns[len(turns) // 2]}, "
              f"mean safe share {sum(len(c['safe']) / c['legal'] for c in items) / max(1, len(items)):.2f}")
    print(f'field games with an eligible event: {len(field)}')


if __name__ == '__main__':
    main()

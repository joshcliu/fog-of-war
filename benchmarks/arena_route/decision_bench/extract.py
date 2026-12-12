#!/usr/bin/env python3
"""Build decision cases from arena games: one player's private history up to a random move.

Each case holds what that player received before every one of its own moves (observations and
clock) and the moves it played, in the format of silent_check_suite/replay.py. A bot is replayed
through the history and asked for its move at the last turn.

  .venv/bin/python benchmarks/arena_route/decision_bench/extract.py \
      data/quality-games-2026-11-23 results/arena-route/decision-cases-v1.jsonl.gz [COUNT]

Run from the main checkout (needs vendor/mit-starter/referee.py and python-chess).
"""
import gzip
import json
from pathlib import Path
import random
import sys

sys.path.insert(0, str(Path.cwd() / 'vendor' / 'mit-starter'))
from referee import FowBoard, fow_moves  # noqa: E402

FILE = 'arena-top30-v4plus.jsonl.gz'
SEED, FIRST_PLY, LAST_PLY = 20261128, 16, 70


def main():
    corpus, output = Path(sys.argv[1]), Path(sys.argv[2])
    count = int(sys.argv[3]) if len(sys.argv) > 3 else 400
    rng = random.Random(SEED)
    games = []
    with gzip.open(corpus / FILE, 'rt') as handle:
        for line in handle:
            if rng.random() < .12:
                games.append(json.loads(line))
    rng.shuffle(games)
    cases = []
    for game in games:
        moves, frames = game['moves'], game['frames']
        if len(moves) <= FIRST_PLY + 2 or game['timeControl']['baseSeconds'] != 180:
            continue
        ply = rng.randrange(FIRST_PLY, min(LAST_PLY, len(moves) - 1))
        board = FowBoard()
        for uci in moves[:ply]:
            board.push(board.parse_uci(uci))
        mover = board.turn
        king = board.king(not mover)
        if king is not None and board.is_attacked_by(mover, king):
            continue        # the mover can take the king: nothing to decide
        side = 'white' if mover else 'black'
        index = 0 if mover else 1
        turns = []
        for k in range(index, ply + 1, 2):
            views = [frames[k][side]] if k == 0 else [frames[k - 1][side], frames[k][side]]
            turns.append(dict(views=views, bank=frames[k]['clocks'][index], move=moves[k]))
        legal, safe = fow_moves(board), []
        for move in legal:
            board.push(move)
            square = board.king(mover)
            if square is not None and not board.is_attacked_by(not mover, square):
                safe.append(move.uci())
            board.pop()
        players = game['players']
        cases.append(dict(id=f"{game['arenaId']}-{ply}", set='decision', arenaId=game['arenaId'], ply=ply, color=side,
                          player=dict(name=players[side]['name'], version=players[side]['version']),
                          turns=turns, safe=safe, legal=len(legal), recordedMove=moves[ply], fen=board.fen()))
        if len(cases) >= count:
            break
    output.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(output, 'wt') as handle:
        for item in cases:
            handle.write(json.dumps(item) + '\n')
    turns = sorted(len(c['turns']) for c in cases)
    print(f'{len(cases)} cases; own turns median {turns[len(turns) // 2]}, max {turns[-1]}; '
          f"mean legal moves {sum(c['legal'] for c in cases) / len(cases):.1f}")


if __name__ == '__main__':
    main()

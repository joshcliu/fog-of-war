#!/usr/bin/env python3
"""Decision cases with the true board at every one of the player's turns, for the board log.

Like extract.py, but each case also carries `truths`: the true position (FEN) before each of the
player's own moves, which the replay harness hands to a logging build so that it can mark which of
its search boards is the real one. The bot's play is not affected.

  .venv/bin/python benchmarks/arena_route/decision_bench/extract_labeled.py \
      data/quality-games-2026-11-23 results/arena-route/labeled-cases-v1.jsonl.gz [COUNT] [SEED]
"""
import gzip
import json
from pathlib import Path
import random
import sys

sys.path.insert(0, str(Path.cwd() / 'vendor' / 'mit-starter'))
from referee import FowBoard  # noqa: E402

FILE = 'arena-top30-v4plus.jsonl.gz'
LAST_PLY = 80


def main():
    corpus, output = Path(sys.argv[1]), Path(sys.argv[2])
    count = int(sys.argv[3]) if len(sys.argv) > 3 else 800
    rng = random.Random(int(sys.argv[4]) if len(sys.argv) > 4 else 20261129)
    games = []
    with gzip.open(corpus / FILE, 'rt') as handle:
        for line in handle:
            if rng.random() < .2:
                games.append(json.loads(line))
    rng.shuffle(games)
    cases = []
    for game in games:
        moves, frames = game['moves'], game['frames']
        if len(moves) < 40 or game['timeControl']['baseSeconds'] != 180:
            continue
        mover = rng.random() < .5                      # whose private history to replay
        side, index = ('white', 0) if mover else ('black', 1)
        last = min(LAST_PLY, len(moves) - 2)
        last -= (last - index) % 2
        board = FowBoard()
        fens = {}
        for ply, uci in enumerate(moves[:last + 1]):
            if ply % 2 == index:
                fens[ply] = board.fen()
            board.push(board.parse_uci(uci))
        turns, truths = [], []
        for k in range(index, last + 1, 2):
            views = [frames[k][side]] if k == 0 else [frames[k - 1][side], frames[k][side]]
            turns.append(dict(views=views, bank=frames[k]['clocks'][index], move=moves[k]))
            truths.append(fens[k])
        players = game['players']
        other = 'black' if mover else 'white'
        cases.append(dict(id=f"{game['arenaId']}-{side[0]}", set='labeled', arenaId=game['arenaId'], ply=last, color=side,
                          player=dict(name=players[side]['name'], version=players[side]['version']),
                          opponent=dict(name=players[other]['name'], version=players[other]['version']),
                          turns=turns, truths=truths, safe=[], legal=0, recordedMove=moves[last]))
        if len(cases) >= count:
            break
    output.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(output, 'wt') as handle:
        for item in cases:
            handle.write(json.dumps(item) + '\n')
    turns = sorted(len(c['turns']) for c in cases)
    names = {}
    for c in cases:
        names[c['opponent']['name']] = names.get(c['opponent']['name'], 0) + 1
    print(f'{len(cases)} cases; own turns median {turns[len(turns) // 2]}; opponents: {sorted(names.items(), key=lambda kv: -kv[1])[:6]}')


if __name__ == '__main__':
    main()

#!/usr/bin/env python3
"""Games of our own studies in the saved-games format, so that the move-model tools can read them.

  python own_games.py OUT.jsonl.gz RUN=OPPONENT_NAME [RUN=OPPONENT_NAME ...]
  ARMS=E2,E2U python own_games.py ...        # only those arms' games

Each RUN/games/*.json.gz becomes one line with `players` (the opponent's side carries OPPONENT_NAME, the
candidate's side "candidate:" plus the arm's name), `moves` and `frames`. Used to ask how well the move model and the
engine terms predict our own bots (prepare_data.py, extract.cpp, engine_values.cpp, engine_terms_eval.py).
"""
import glob
import gzip
import json
import os
import sys


def main():
    out, written = sys.argv[1], 0
    arms = {x for x in os.environ.get('ARMS', '').split(',') if x}
    with gzip.open(out, 'wt') as handle:
        for spec in sys.argv[2:]:
            run, opponent = spec.split('=', 1)
            for path in sorted(glob.glob(f'{run}/games/*.json.gz')):
                arm, _, color = os.path.basename(path)[:-len('.json.gz')].rsplit('-', 2)
                game = json.load(gzip.open(path, 'rt'))
                moves = [frame['move'] for frame in game['frames'][1:]]
                names = {color: 'candidate:' + arm, 'black' if color == 'white' else 'white': opponent}
                if arms and arm not in arms:
                    continue
                handle.write(json.dumps(dict(id=game.get('id'), result=game.get('result'), moves=moves, frames=game['frames'],
                                             players={side: dict(name=names[side], version=0) for side in ('white', 'black')})) + '\n')
                written += 1
    print(f'{written} games written to {out}', file=sys.stderr)


if __name__ == '__main__':
    main()

"""Controlled retention experiment on identical recorded observation histories.

No move selection or hidden board is supplied to the trackers. Measures
approximate-belief depletion, not playing strength or calibrated posterior mass.
"""
import argparse
import json
from pathlib import Path
import random
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT/'agent'), str(ROOT/'vendor/mit-starter')]
import chess
from reference.belief import BeliefLimit
from reference.native import NativeBelief


def replay_game(replay, color, retained, seed, capacity):
    belief = NativeBelief(color == 'white', capacity)
    rng = random.Random(seed)
    reductions, observations, depleted = 0, 0, None
    started = time.perf_counter()
    try:
        for frame in replay['frames']:
            if frame is replay['frames'][-1] and replay['reason'] in (
                    'King capturable', 'Threefold repetition', '50-move rule', 'No legal moves'):
                break
            view = frame[color]
            try:
                belief.observe(view)
            except BeliefLimit:
                reductions += 1
                belief.retain_sample(retained, rng)
                try:
                    belief.observe(view)
                except RuntimeError as error:
                    if str(error) != 'Native belief: empty':
                        raise
                    depleted = frame['ply']
                    break
            except RuntimeError as error:
                if str(error) != 'Native belief: empty':
                    raise
                depleted = frame['ply']
                break
            observations += 1
            if (frame['ply'] % 2 == 0) == (color == 'white') and frame['ply']+1 < len(replay['frames']):
                belief.record_move(chess.Move.from_uci(replay['frames'][frame['ply']+1]['move']))
        return {'reductions': reductions, 'depletedAtPly': depleted,
                'observationsProcessed': observations, 'seconds': time.perf_counter()-started}
    finally:
        belief.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--retained', type=int, nargs='+', default=[128, 4096])
    parser.add_argument('--repeats', type=int, default=3)
    parser.add_argument('--capacity', type=int, default=1_000_000)
    args = parser.parse_args()
    if min(*args.retained, args.repeats, args.capacity) < 1:
        parser.error('all counts must be positive')
    source = json.loads((args.directory/'summary.json').read_text())
    records = []
    for game in source['games']:
        replay = json.loads((args.directory/game['replay']).read_text())
        for repeat in range(args.repeats):
            for retained in args.retained:
                row = {'seed': game['seed'], 'color': game['color'],
                       'repeat': repeat, 'retained': retained,
                       **replay_game(replay, game['color'], retained,
                                     game['seed']*100+repeat, args.capacity)}
                records.append(row)
        print(game['seed'], game['color'], 'finished', flush=True)
        summary = {}
        for retained in args.retained:
            rows = [r for r in records if r['retained'] == retained]
            summary[retained] = {
                'runs': len(rows), 'depletedRuns': sum(r['depletedAtPly'] is not None for r in rows),
                'observationsProcessed': sum(r['observationsProcessed'] for r in rows),
                'reductions': sum(r['reductions'] for r in rows),
            }
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps({'source': str(args.directory), 'capacity': args.capacity,
                                          'summary': summary, 'runs': records}, indent=2)+'\n')
    print(json.dumps(summary, indent=2), flush=True)


if __name__ == '__main__':
    main()

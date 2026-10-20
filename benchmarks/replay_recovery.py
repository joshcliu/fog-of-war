"""Compare checkpoint recovery on identical observations; no hidden board input."""
import argparse
import hashlib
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
from research.recovery import Recovery


def replay_game(replay, color, retained, seed, capacity, checkpoints):
    belief = NativeBelief(color == 'white', capacity)
    rng = random.Random(seed)
    recovery_rng = random.Random(seed + 1000000)
    recovery = Recovery(belief, recovery_rng, checkpoints)
    reductions, observations, depleted = 0, 0, None
    started = time.perf_counter()
    try:
        for frame in replay['frames']:
            if frame is replay['frames'][-1] and replay['reason'] in (
                    'King capturable', 'Threefold repetition', '50-move rule', 'No legal moves'):
                break
            view = frame[color]
            recovery.record('observe', view)
            failed = False
            try:
                try:
                    belief.observe(view)
                except BeliefLimit:
                    recovery.save(len(recovery.operations)-1)
                    reductions += 1
                    belief.retain_sample(retained, rng)
                    belief.observe(view)
            except RuntimeError as error:
                if str(error) != 'Native belief: empty':
                    raise
                failed = True
            if failed and (not checkpoints or not recovery.recover(time.perf_counter()+2., retained)):
                depleted = frame['ply']
                break
            observations += 1
            if (frame['ply'] % 2 == 0) == (color == 'white') and frame['ply']+1 < len(replay['frames']):
                uci = replay['frames'][frame['ply']+1]['move']
                recovery.record('move', uci)
                belief.record_move(chess.Move.from_uci(uci))
        return {'reductions': reductions, 'depletedAtPly': depleted,
                'observationsProcessed': observations, 'seconds': time.perf_counter()-started,
                'recoveryAttempts': recovery.attempts, 'recoveries': recovery.successes,
                'checkpointPositions': sum(len(b.positions) for _, b in recovery.checkpoints)}
    finally:
        recovery.close()
        belief.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directories', type=Path, nargs='+')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--retained', type=int, nargs='+', default=[4096])
    parser.add_argument('--checkpoints', type=int, nargs='+', default=[0, 2])
    parser.add_argument('--repeats', type=int, default=3)
    parser.add_argument('--capacity', type=int, default=1_000_000)
    args = parser.parse_args()
    records = []
    sources = {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
               for p in [Path(__file__), ROOT/'research/recovery.py', ROOT/'reference/native.py',
                         ROOT/'native/belief.cpp', ROOT/'reference/assets/libfogbelief.so']}
    for directory in args.directories:
        source = json.loads((directory/'summary.json').read_text())
        for game in source['games']:
            replay = json.loads((directory/game['replay']).read_text())
            for repeat in range(args.repeats):
                for retained in args.retained:
                    for checkpoints in args.checkpoints:
                        records.append({
                            'source': str(directory), 'seed': game['seed'], 'color': game['color'],
                            'repeat': repeat, 'retained': retained, 'checkpoints': checkpoints,
                            **replay_game(replay, game['color'], retained, game['seed']*100+repeat,
                                          args.capacity, checkpoints)})
            summary = {}
            for retained in args.retained:
                for checkpoints in args.checkpoints:
                    rows = [r for r in records if r['retained'] == retained and r['checkpoints'] == checkpoints]
                    summary[f'{retained}/{checkpoints}'] = {
                        'runs': len(rows), 'depletedRuns': sum(r['depletedAtPly'] is not None for r in rows),
                        'observationsProcessed': sum(r['observationsProcessed'] for r in rows),
                        'recoveries': sum(r['recoveries'] for r in rows),
                        'seconds': sum(r['seconds'] for r in rows)}
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(json.dumps({'capacity': args.capacity, 'sourceSha256': sources,
                                               'summary': summary, 'runs': records}, indent=2)+'\n')
            print(directory.name, game['seed'], game['color'], json.dumps(summary), flush=True)


if __name__ == '__main__':
    main()

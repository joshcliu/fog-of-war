"""Replay recorded *observations* through the full native position enumerator.

Never gives the enumerator a hidden board. Prior decision counts are an
independent Python-backend oracle on identical histories; these are speed
comparisons, not new win-rate evidence.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT/'agent'), str(ROOT/'vendor/mit-starter')]
import chess
from reference.native import NativeBelief


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    old = json.loads((args.directory/'summary.json').read_text())
    results = []
    for game in old['games']:
        replay = json.loads((args.directory/game['replay']).read_text())
        side = game['color'] == 'white'
        belief = NativeBelief(side)
        decisions, errors = [], []
        pending = 0.
        try:
            for frame in replay['frames']:
                if frame is replay['frames'][-1] and replay['reason'] in (
                        'King capturable', 'Threefold repetition', '50-move rule', 'No legal moves'):
                    break  # Terminal positions are never sent to the agents.
                start = time.perf_counter()
                try:
                    belief.observe(frame[game['color']])
                except Exception as error:
                    errors.append({'ply': frame['ply'], 'error': str(error)})
                    break
                pending += time.perf_counter() - start
                if (frame['ply'] % 2 == 0) == side:
                    index = len(decisions)
                    previous = game['metrics'][index] if index < len(game['metrics']) else None
                    row = {'ply': frame['ply'], 'positions': len(belief.positions),
                           'nativeSeconds': pending,
                           'pythonSeconds': previous['beliefSeconds'] if previous else None,
                           'pythonPositions': previous['positions'] if previous else None}
                    if previous and previous['positions'] != row['positions']:
                        raise AssertionError(row)
                    decisions.append(row)
                    pending = 0.
                    if frame['ply'] + 1 < len(replay['frames']):
                        start = time.perf_counter()
                        belief.record_move(chess.Move.from_uci(replay['frames'][frame['ply']+1]['move']))
                        row['recordMoveSeconds'] = time.perf_counter() - start
        finally:
            belief.close()
        result = {'seed': game['seed'], 'color': game['color'], 'decisions': decisions, 'errors': errors}
        results.append(result)
        print(game['seed'], game['color'], 'peak', max(d['positions'] for d in decisions),
              'seconds', round(sum(d['nativeSeconds'] for d in decisions), 3), errors, flush=True)
        report = {'games': results,
                  'nativeSourceSha256': hashlib.sha256((ROOT/'native/belief.cpp').read_bytes()).hexdigest(),
                  'source': str(args.directory), 'allComparedCountsEqual': True}
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, indent=2)+'\n')


if __name__ == '__main__':
    main()

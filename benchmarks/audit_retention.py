"""Matched-history comparison of uniform and king-stratified emergency retention.

No search or wall-clock cutoff. The replay's hidden board is used exclusively
by the offline coverage endpoint, after each observation has been processed.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'vendor/mit-starter'))
from referee import FowBoard


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--executable', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--repeats', type=int, default=3)
    parser.add_argument('--capacity', type=int, default=1000000)
    parser.add_argument('--retained', type=int, default=4096)
    parser.add_argument('--modes', type=int, choices=[0,1,2], nargs='+', default=[0,1],
                        help='0 uniform, 1 king-stratified, 2 threat-stratified')
    parser.add_argument('--resume', action='store_true', help='Skip already completed records in --output')
    args = parser.parse_args()
    study = json.loads((args.directory / 'summary.json').read_text())
    records = []
    if args.resume:
        saved = json.loads(args.output.read_text())
        for key in ('capacity', 'retained', 'repeats', 'directory', 'executable'):
            current = getattr(args, key)
            if saved['config'][key] != (str(current) if isinstance(current, Path) else current):
                raise ValueError(f'Resume configuration mismatch: {key}')
        if saved['binarySha256'] != hashlib.sha256(args.executable.read_bytes()).hexdigest():
            raise ValueError('Resume executable changed')
        records = saved['records']
    labels = {0:'uniform',1:'king',2:'threat'}
    if args.resume and saved['config'].get('modes',[0,1]) != args.modes:
        raise ValueError('Resume modes mismatch')
    done = {(r['gameSeed'], r['color'], r['samplingSeed'], r['mode']) for r in records}
    for game in study['games']:
        replay = json.loads((args.directory / game['replay']).read_text())
        board = FowBoard()
        commands = []
        for before, after in zip(replay['frames'], replay['frames'][1:]):
            commands += ['observe ' + before[game['color']],
                         'coverage ' + board.fen(en_passant='fen', promoted=True)]
            if board.turn == (game['color'] == 'white'):
                commands.append('move ' + after['move'])
            board.push_uci(after['move'])
        for seed in range(1, args.repeats + 1):
            for mode in args.modes:
                if (game['seed'], game['color'], seed, labels[mode]) in done:
                    continue
                header = f'{int(game["color"] == "white")} {args.capacity} {args.retained} {seed} {mode}'
                started = time.perf_counter()
                proc = subprocess.run([str(args.executable.resolve()), '--probe', 'belief-audit'],
                                      input='\n'.join([header, *commands]) + '\n',
                                      text=True, capture_output=True, timeout=180)
                coverage = [json.loads(line) for line in proc.stdout.splitlines()]
                record = {
                    'gameSeed': game['seed'], 'color': game['color'], 'samplingSeed': seed,
                    'mode': labels[mode], 'elapsedSeconds': time.perf_counter() - started,
                    'returncode': proc.returncode, 'stderr': proc.stderr,
                    'availableObservations': len(replay['frames']) - 1, 'coverage': coverage,
                    'observations': len(coverage),
                    'trueStatePresent': sum(c['containsTrueState'] for c in coverage),
                    'firstMissingTruth': next((i for i, c in enumerate(coverage) if not c['containsTrueState']), None),
                }
                records.append(record)
                args.output.write_text(json.dumps({
                    'config': {k: str(v) if isinstance(v, Path) else v for k, v in vars(args).items()},
                    'binarySha256': hashlib.sha256(args.executable.read_bytes()).hexdigest(),
                    'qualification': __doc__, 'records': records}, indent=2) + '\n')
                print(game['seed'], game['color'], seed, record['mode'],
                      record['observations'], record['trueStatePresent'], record['stderr'].strip(), flush=True)


if __name__ == '__main__':
    main()

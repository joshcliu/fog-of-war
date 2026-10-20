"""Reconstruct losing private histories, then audit coverage using offline truth.

Reconstruction uses capacity-based reduction with fixed seeds, not live wall
clock deadlines. Exact cases are comparable directly. Approximate cases are
diagnostics and are not claimed to reproduce the live sampled set.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'vendor/mit-starter')]
from referee import FowBoard


def audit(directory, executable, seed=1):
    study = json.loads((directory / 'summary.json').read_text())
    output = []
    for game in study['games']:
        if game['score'] != 0 or game['reason'] != 'King capturable':
            continue
        replay = json.loads((directory / game['replay']).read_text())
        side = game['color'] == 'white'
        commands = [f'{int(side)} 1000000 4096 {seed} 0']
        board = FowBoard()
        for before, after in zip(replay['frames'], replay['frames'][1:]):
            commands.append('observe ' + before[game['color']])
            if board.turn == side:
                if after == replay['frames'][-1]:
                    commands.append('audit ' + after['move'] + ' ' +
                                    board.fen(en_passant='fen', promoted=True))
                    break
                commands.append('move ' + after['move'])
            board.push_uci(after['move'])
        result = subprocess.run([str(executable.resolve()), '--probe', 'belief-audit'],
                                input='\n'.join(commands) + '\n', capture_output=True,
                                text=True, timeout=180)
        entry = {'seed': game['seed'], 'color': game['color'],
                 'liveMetrics': game['metrics'][-1],
                 'returncode': result.returncode, 'stderr': result.stderr,
                 'commands': commands}
        if result.returncode == 0:
            entry['audit'] = json.loads(result.stdout)
        output.append(entry)
        print(game['seed'], game['color'], entry.get('audit', entry['stderr']), flush=True)
    return {'games': output, 'binarySha256': hashlib.sha256(executable.read_bytes()).hexdigest(),
            'reconstructionSeed': seed, 'qualification': __doc__}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--executable', type=Path, default=ROOT / 'reference/assets/obscuro')
    parser.add_argument('--seed', type=int, default=1)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    args.output.write_text(json.dumps(audit(args.directory, args.executable, args.seed), indent=2) + '\n')

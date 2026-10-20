"""Reconstruct a public losing player's private history with our belief tracker.

This does not run or reproduce that player's bot. The final full board is used
only by the offline audit to measure truth coverage after reconstruction.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'vendor/mit-starter'))
from referee import FowBoard


def audit(directory, ids, executable, seed):
    entries = []
    for gid in ids:
        replay = json.loads((directory / 'replays' / f'{gid}.json').read_text())
        if replay['reason'] != 'King capturable':
            raise ValueError('Expected a king-exposure ending')
        color = 'black' if replay['result'] == '1-0' else 'white'
        side = color == 'white'
        commands = [f'{int(side)} 1000000 4096 {seed} 0']
        board = FowBoard()
        for before, after in zip(replay['frames'], replay['frames'][1:]):
            commands.append('observe ' + before[color])
            if board.turn == side:
                if after == replay['frames'][-1]:
                    commands.append('audit ' + after['move'] + ' ' + board.fen(en_passant='fen', promoted=True))
                    break
                commands.append('move ' + after['move'])
            board.push_uci(after['move'])
        try:
            run = subprocess.run([str(executable.resolve()), '--probe', 'belief-audit'],
                                 input='\n'.join(commands)+'\n', capture_output=True, text=True, timeout=120)
            entry = {'id': gid, 'color': color, 'team': replay[color], 'commands': commands,
                     'returncode': run.returncode, 'stderr': run.stderr,
                     'audit': json.loads(run.stdout) if run.returncode == 0 else None}
        except subprocess.TimeoutExpired:
            entry = {'id': gid, 'color': color, 'team': replay[color], 'commands': commands, 'error': 'timeout'}
        entries.append(entry)
        value = entry.get('audit')
        print(gid, {k: value[k] for k in ('positions', 'containsTrueState', 'approximate', 'reductions')}
              if value else entry.get('error', entry.get('stderr')), flush=True)
    return {'games': entries, 'seed': seed, 'binarySha256': hashlib.sha256(executable.read_bytes()).hexdigest(),
            'limits': 'Our private-history reconstruction, not the arena bot state. Capacity-based approximation '
                      'does not reproduce live clock-based sampling. Risk fractions are uniform feasible-world '
                      'fractions, not calibrated probabilities. Hidden truth is used only for the final audit.'}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    parser.add_argument('ids', nargs='+')
    parser.add_argument('--executable', type=Path, default=ROOT / 'reference/assets/obscuro')
    parser.add_argument('--seed', type=int, default=1)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    args.output.write_text(json.dumps(audit(args.directory, args.ids, args.executable, args.seed), indent=2)+'\n')

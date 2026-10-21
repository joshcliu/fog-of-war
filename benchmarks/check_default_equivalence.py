"""Check unchanged defaults on fixed work and identical private histories."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'vendor/mit-starter'))
from referee import FowBoard, observation


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('baseline', type=Path)
    parser.add_argument('candidate', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    fixtures = []
    fields = ['move', 'strategy', 'positions', 'rootWorlds', 'carriedWorlds',
              'offPathWorlds', 'freshWorlds', 'infosets', 'iterations', 'expansions',
              'stockfishCalls', 'pmax', 'mixedActions']
    for side in (False, True):
        board = FowBoard()
        lines = [f'{int(side)} 12 16 1123']
        for move in ['e2e4', 'e7e5', 'g1f3', 'b8c6', 'f1b5', 'a7a6', 'b5a4', 'g8f6']:
            lines.append('observe '+observation(board, side))
            if board.turn == side:
                lines += ['solve', 'move '+move]
            board.push_uci(move)
        text = '\n'.join(lines)+'\n'
        outputs = []
        for root in (args.baseline, args.candidate):
            result = subprocess.run([str((root/'reference/assets/obscuro').resolve()),
                                     '--probe', 'replay'], input=text, text=True,
                                    capture_output=True, timeout=120, check=True)
            outputs.append([{k: row[k] for k in fields}
                            for row in map(json.loads, result.stdout.splitlines())])
        if outputs[0] != outputs[1]:
            raise AssertionError(f'Default fixed-work mismatch for side {side}: {outputs}')
        fixtures.append({'side': 'white' if side else 'black', 'input': text,
                         'decisions': outputs[0], 'equal': True})
    report = {'scope': 'Flag-off fixed-work serial search parity on8decisions; not timed-game equivalence.',
              'binaries': {str(p): hashlib.sha256((p/'reference/assets/obscuro').read_bytes()).hexdigest()
                           for p in (args.baseline, args.candidate)}, 'fixtures': fixtures}
    args.output.write_text(json.dumps(report, indent=2)+'\n')
    print('Default fixed-work equivalence passed for8decisions.')


if __name__ == '__main__':
    main()

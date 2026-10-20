"""Run the frozen first study sequentially, preserving per-game replays."""
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
COMPARISONS = [
    ('random', 'capture'), ('belief', 'capture'), ('visible', 'capture'),
    ('belief', 'visible'), ('uniform-prior', 'capture'),
    ('zero-risk', 'capture'), ('belief', 'random'),
]


def main():
    for candidate, opponent in COMPARISONS:
        name = f'heldout-{candidate}-{opponent}'
        output = ROOT / 'results' / name
        log = ROOT / 'results' / f'{name}.log'
        log.parent.mkdir(parents=True, exist_ok=True)
        if output.exists() or log.exists():
            raise SystemExit(f'Refusing to overwrite existing experiment: {name}')
        print(f'Starting {candidate} vs {opponent}', flush=True)
        with log.open('w') as stream:
            subprocess.run([
                sys.executable, str(ROOT / 'benchmarks/simulate.py'),
                '--candidate', candidate, '--opponent', opponent,
                '--pairs', '20', '--seed', '1001', '--particles', '256',
                '--output', str(output),
            ], cwd=ROOT, stdout=stream, stderr=subprocess.STDOUT, check=True)
        data = json.loads((output / 'summary.json').read_text())
        print(json.dumps({'comparison': name, **data['summary']}), flush=True)


if __name__ == '__main__':
    main()

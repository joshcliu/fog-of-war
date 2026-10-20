"""Exercise the actual submission ZIP outside the development checkout."""
from pathlib import Path
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'vendor/mit-starter'))
from referee import run_match


def main():
    with tempfile.TemporaryDirectory(prefix='fogitos-package-') as directory:
        with zipfile.ZipFile(ROOT / 'dist/fogitos.zip') as archive:
            archive.extractall(directory)
        bot = ['env', '-u', 'PYTHONPATH', f'PYTHON={sys.executable}',
               'bash', str(Path(directory) / 'run.sh'), '--seed', '21']
        opponent = [sys.executable, '-u',
                    str(ROOT / 'vendor/mit-starter/baseline.py'), '--seed', '22']
        for color in ('white', 'black'):
            players = (bot, opponent) if color == 'white' else (opponent, bot)
            replay = run_match(*players, base=180, increment=2, max_plies=1000)
            print(f'Packaged bot {color}: {replay["result"]}, '
                  f'{replay["reason"]}, {len(replay["frames"])-1} plies')
            if replay.get('failedSide') or replay['result'] == '*':
                raise SystemExit('Packaged bot failed; inspect the protocol/runtime.')


if __name__ == '__main__':
    main()

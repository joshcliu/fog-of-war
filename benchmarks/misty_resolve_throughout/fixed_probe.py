"""Early-turn fixed-work parity; each arm runs in its own process."""
import argparse
from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.misty_resolve_throughout.configuration import configure
from benchmarks.misty_coalesced_kluss import fixed_probe as parent


def main():
    p = argparse.ArgumentParser(add_help=False)
    p.add_argument('--resolve-throughout', action='store_true')
    a, rest = p.parse_known_args()
    parent.configure = lambda stockfish: configure(stockfish, a.resolve_throughout)
    sys.argv = [str(Path(parent.__file__)), *rest]
    parent.main()


if __name__ == '__main__':
    main()

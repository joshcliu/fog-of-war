"""Instrumentation launcher; frozen candidate code and settings stay unchanged."""
import argparse
from pathlib import Path
import runpy
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.misty_live_trace.instrument import Tracer


def main():
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument('--trace', type=Path)
    parser.add_argument('--stacks', type=Path)
    parser.add_argument('--fixed-probe', action='store_true')
    parser.add_argument('--stockfish', required=True)
    args, rest = parser.parse_known_args()
    from benchmarks.misty_uci import adapter as frozen
    frozen.configure(args.stockfish)
    tracer = Tracer(args.trace, args.stacks)
    tracer.install()
    target = ROOT/'benchmarks/misty_uci'/('multiroot_probe.py' if args.fixed_probe else 'adapter.py')
    sys.argv = [str(target), *rest, '--stockfish', args.stockfish]
    try:
        if args.fixed_probe:
            runpy.run_path(str(target), run_name='__main__')
        else:
            frozen.main()
    finally:
        tracer.close()


if __name__ == '__main__':
    main()

"""Opt-in all-game resolving on the frozen system-allocator controller."""
import argparse
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def main():
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument('--resolve-throughout', action='store_true')
    args, rest = parser.parse_known_args()
    if not args.resolve_throughout:
        manifest = json.loads((ROOT / 'results/sketch5-misty-system-allocator-2026-11-02-v1/installation-manifest.json').read_text())
        os.execv(manifest['python'], [manifest['python'],
            str(ROOT / 'benchmarks/misty_system_allocator/adapter.py'),
            '--system-allocator', *rest])
    if not all(flag in rest for flag in
               ('--bounded', '--king-guard', '--deadline-contract', '--coalesced-kluss')):
        raise ValueError('All-game resolving requires the frozen controller flags')
    # configure retains the original function before the controller hook changes.
    from benchmarks.misty_resolve_throughout.configuration import configure
    from benchmarks.misty_deadline_contract import adapter as controller
    from benchmarks.misty_coalesced_kluss import adapter as parent
    controller.configure = lambda stockfish: configure(stockfish, enabled=True)
    sys.argv = [str(Path(parent.__file__)), *rest]
    parent.main()


if __name__ == '__main__':
    main()

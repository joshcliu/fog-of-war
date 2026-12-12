"""Explicit tree-refinement entry point; disabled mode runs the frozen parent."""
import argparse
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def main():
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument('--tree-refinement', action='store_true')
    parser.add_argument('--resolve-throughout', action='store_true')
    parser.add_argument('--source', type=Path)
    parser.add_argument('--coalesced-kluss', action='store_true')
    args, rest = parser.parse_known_args()
    if not args.tree_refinement:
        manifest = json.loads((ROOT / 'results/sketch5-misty-system-allocator-2026-11-02-v1/installation-manifest.json').read_text())
        flags = ['--coalesced-kluss'] if args.coalesced_kluss else []
        if args.resolve_throughout:
            entry = ROOT / 'benchmarks/misty_resolve_throughout/adapter.py'
            flags += ['--resolve-throughout']
        else:
            entry = ROOT / 'benchmarks/misty_system_allocator/adapter.py'
            flags += ['--system-allocator']
        os.execv(manifest['python'], [manifest['python'], str(entry), *flags, *rest])
    if not args.source or not args.resolve_throughout or not args.coalesced_kluss:
        raise ValueError('Refinement requires its registered overlay and all-game parent')
    if not all(flag in rest for flag in ('--bounded', '--king-guard', '--deadline-contract')):
        raise ValueError('Missing frozen controller flags')
    from benchmarks.misty_tree_refinement.configuration import configure
    from benchmarks.misty_deadline_contract import adapter as controller
    # Enter the controller directly: configure must install the overlay before
    # any engine import. It also activates the unchanged coalesced KLUSS scan.
    controller.configure = lambda stockfish: configure(
        stockfish, args.source, enabled=True, resolve_throughout=True)
    sys.argv = [str(Path(controller.__file__)), *rest]
    controller.main()


if __name__ == '__main__':
    main()

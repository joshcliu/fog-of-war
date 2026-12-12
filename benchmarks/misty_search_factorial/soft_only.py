"""Soft neighborhood selection without the independent tree-refinement change.

The disabled path execs the frozen 18.5/24 parent. The enabled path changes only
the controller type; the original all-game-resolving configuration still runs.
"""
import argparse
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def main():
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument('--soft-neighborhood', action='store_true')
    args, rest = parser.parse_known_args()
    parent = ROOT / 'benchmarks/misty_resolve_throughout/adapter.py'
    if not args.soft_neighborhood:
        manifest = json.loads((ROOT / 'results/sketch5-misty-system-allocator-2026-11-02-v1/installation-manifest.json').read_text())
        os.execv(manifest['python'], [manifest['python'], str(parent), *rest])
    required = ('--bounded', '--king-guard', '--deadline-contract',
                '--coalesced-kluss', '--resolve-throughout')
    if not all(flag in rest for flag in required):
        raise ValueError('Soft-only requires the complete frozen parent configuration')
    if '--tree-refinement' in rest or '--source' in rest:
        raise ValueError('The soft-only arm cannot load a refinement overlay')
    from benchmarks.misty_deadline_contract import adapter as controller
    from benchmarks.misty_soft_selection.adapter import SoftController
    from benchmarks.misty_resolve_throughout import adapter as entry
    controller.Controller = SoftController
    sys.argv = [str(parent), *rest]
    entry.main()


if __name__ == '__main__':
    main()

"""Default-off descendant-selection ablation; unchanged parent delegation."""
import argparse
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def main():
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument('--root-descendant-search', action='store_true')
    args, rest = parser.parse_known_args()
    parent_path = ROOT/'benchmarks/misty_idle_budget/adapter.py'
    if not args.root_descendant_search:
        manifest = json.loads((ROOT/'results/sketch5-misty-system-allocator-2026-11-02-v1/installation-manifest.json').read_text())
        os.execv(manifest['python'], [manifest['python'], str(parent_path), *rest])
    required = ('--idle-belief-budget', '--resolve-throughout', '--bounded',
                '--king-guard', '--deadline-contract', '--coalesced-kluss')
    if not all(flag in rest for flag in required):
        raise ValueError('Descendant search requires the frozen idle-budget parent flags')
    from benchmarks.misty_descendant_search.configuration import install
    from benchmarks.misty_idle_budget import adapter as parent
    install()
    sys.argv = [str(parent_path), *rest]
    parent.main()


if __name__ == '__main__':
    main()

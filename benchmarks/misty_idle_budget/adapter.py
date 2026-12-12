"""The experimental flag is off by default; delegate directly when absent."""
import argparse
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def main():
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument('--idle-belief-budget', action='store_true')
    args, rest = parser.parse_known_args()
    parent_path = ROOT/'benchmarks/misty_resolve_throughout/adapter.py'
    if not args.idle_belief_budget:
        manifest = json.loads((ROOT/'results/sketch5-misty-system-allocator-2026-11-02-v1/installation-manifest.json').read_text())
        os.execv(manifest['python'], [manifest['python'], str(parent_path), *rest])
    required = ('--resolve-throughout', '--bounded', '--king-guard',
                '--deadline-contract', '--coalesced-kluss')
    if not all(flag in rest for flag in required):
        raise ValueError('Idle belief budget requires the frozen resolve-throughout controller flags')
    from benchmarks.misty_idle_budget.policy import Controller
    from benchmarks.misty_deadline_contract import adapter as controller
    from benchmarks.misty_resolve_throughout import adapter as parent
    controller.Controller = Controller
    sys.argv = [str(parent_path), *rest]
    parent.main()


if __name__ == '__main__':
    main()

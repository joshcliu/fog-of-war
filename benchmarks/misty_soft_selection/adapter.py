"""Opt-in upstream soft neighborhood selection on the frozen refinement parent."""
import argparse
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.misty_deadline_contract.adapter import Controller as FrozenController


class SoftController(FrozenController):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        engine = self.strategy._engine
        if engine._kluss_soft is not None:
            self.close()
            raise ValueError('Unexpected parent neighborhood override')
        engine._kluss_soft = True

    def play(self, *args, **kwargs):
        move, row = super().play(*args, **kwargs)
        row['softNeighborhood'] = self.strategy._engine._kluss_soft is True
        return move, row


def controller_type(enabled=False):
    return SoftController if enabled else FrozenController


def main():
    p = argparse.ArgumentParser(add_help=False)
    p.add_argument('--soft-neighborhood', action='store_true')
    args, rest = p.parse_known_args()
    parent = ROOT / 'benchmarks/misty_tree_refinement/adapter.py'
    if not args.soft_neighborhood:
        manifest = json.loads((ROOT / 'results/sketch5-misty-tree-refinement-diagnostic-2026-11-02-v2/installation-manifest.json').read_text())
        os.execv(manifest['python'], [manifest['python'], str(parent), *rest])
    required = ('--bounded', '--king-guard', '--deadline-contract', '--coalesced-kluss',
                '--resolve-throughout', '--tree-refinement', '--source')
    if not all(flag in rest for flag in required):
        raise ValueError('Soft neighborhood requires the complete registered parent configuration')
    from benchmarks.misty_deadline_contract import adapter as controller
    from benchmarks.misty_tree_refinement import adapter as entry
    controller.Controller = controller_type(True)
    sys.argv = [str(parent), *rest]
    entry.main()


if __name__ == '__main__':
    main()

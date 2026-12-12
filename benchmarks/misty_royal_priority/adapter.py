"""One opt-in final-policy change on the frozen 18.5/24 resolving parent."""
import argparse
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.misty_deadline_contract.adapter import Controller as ParentController
from benchmarks.misty_royal_priority.policy import installed


class Controller(ParentController):
    def play(self, *args, **kwargs):
        import fow_bounded as runtime
        with installed(runtime, True):
            move, row = super().play(*args, **kwargs)
        row['royalPriorityEnabled'] = True
        return move, row


def main():
    p = argparse.ArgumentParser(add_help=False)
    p.add_argument('--royal-priority', action='store_true')
    a, rest = p.parse_known_args()
    parent = ROOT / 'benchmarks/misty_resolve_throughout/adapter.py'
    if not a.royal_priority:
        m = json.loads((ROOT / 'results/sketch5-misty-system-allocator-2026-11-02-v1/installation-manifest.json').read_text())
        os.execv(m['python'], [m['python'], str(parent), *rest])
    if not all(flag in rest for flag in ('--bounded', '--king-guard',
            '--deadline-contract', '--coalesced-kluss', '--resolve-throughout')):
        raise ValueError('Requires frozen all-game resolving parent')
    from benchmarks.misty_deadline_contract import adapter as controller
    from benchmarks.misty_resolve_throughout import adapter as entry
    controller.Controller = Controller
    sys.argv = [str(parent), *rest]
    entry.main()


if __name__ == '__main__':
    main()

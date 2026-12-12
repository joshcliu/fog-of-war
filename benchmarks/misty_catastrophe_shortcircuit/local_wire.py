"""Mac-only wire launcher using the frozen controller loop and RSS supervision.

The /proc telemetry shim reports unavailable VM as zero, as in prior registered
Mac diagnostics. The parent runner enforces real process-tree RSS externally.
It changes no observation, move, belief, search or clock input.
"""
import argparse
from functools import partial
from pathlib import Path
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def main():
    if sys.platform != 'darwin':
        raise ValueError('Local Mac diagnostic launcher only')
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument('--arm', choices=('parent','shortcut'), required=True)
    args, rest = parser.parse_known_args()
    from benchmarks.misty_deadline_contract import adapter
    from benchmarks.misty_resolve_throughout.configuration import configure
    from benchmarks.misty_hidden_captor.integration import portable_read
    if args.arm == 'shortcut':
        from benchmarks.misty_catastrophe_shortcircuit.policy import Controller
        adapter.Controller = partial(Controller, catastrophe_shortcircuit=True)
    else:
        from benchmarks.misty_idle_budget.policy import Controller
        adapter.Controller = Controller
    adapter.configure = lambda sf: configure(sf, enabled=True)
    sys.argv = [adapter.__file__, *rest]
    with patch.object(Path, 'read_text', portable_read):
        adapter.main()


if __name__ == '__main__': main()

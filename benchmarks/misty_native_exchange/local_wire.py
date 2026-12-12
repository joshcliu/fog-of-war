"""Mac safety launcher: ordinary history, fixed parent, isolated native guard.

The common /proc shim reports unavailable VM as zero. The study supervisor
enforces actual process-tree RSS; no game or private-history inputs change.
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
        raise ValueError('Local Mac safety launcher only')
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument('--arm', choices=('parent', 'native'), required=True)
    parser.add_argument('--exchange-library', type=Path)
    args, rest = parser.parse_known_args()
    if (args.arm == 'native') != (args.exchange_library is not None):
        raise ValueError('Only the native arm requires an exchange library')
    from benchmarks.misty_deadline_contract import adapter
    from benchmarks.misty_resolve_throughout.configuration import configure
    from benchmarks.misty_hidden_captor.integration import portable_read
    if args.arm == 'native':
        from benchmarks.misty_native_exchange.policy import Controller
        adapter.Controller = partial(Controller, native_exchange=True,
                                     exchange_library=str(args.exchange_library.resolve()))
    else:
        from benchmarks.misty_idle_budget.policy import Controller
        adapter.Controller = Controller
    adapter.configure = lambda sf: configure(sf, enabled=True)
    sys.argv = [adapter.__file__, *rest]
    with patch.object(Path, 'read_text', portable_read):
        adapter.main()


if __name__ == '__main__':
    main()

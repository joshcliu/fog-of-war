"""Explicit composition of existing early-risk scheduling and larger search.

No switches set: delegate to the previous immutable entrypoint. Early scheduling
alone is the control for the large-tree composition, not a promoted incumbent.
"""
import argparse
from functools import partial
import os
from pathlib import Path
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def main():
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument('--early-king-guard', action='store_true')
    early, rest = parser.parse_known_args()
    original = ROOT/'benchmarks/misty_tree_capacity/adapter.py'
    if not early.early_king_guard:
        os.execv(sys.executable, [sys.executable, str(original), *rest])
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument('--large-tree', action='store_true')
    parser.add_argument('--source', type=Path)
    parser.add_argument('--local-portable', action='store_true')
    args, rest = parser.parse_known_args(rest)
    from benchmarks.misty_deep_refinement.adapter import REQUIRED
    if not all(flag in rest for flag in REQUIRED):
        raise ValueError('Requires frozen idle-budget parent flags')
    if args.large_tree and args.source is None:
        raise ValueError('Missing isolated source overlay')
    if args.source is not None and not args.large_tree:
        raise ValueError('Source overlay requires --large-tree')
    if args.local_portable and sys.platform != 'darwin':
        raise ValueError('Mac telemetry shim only')
    from benchmarks.misty_early_guard.controller import Controller
    from benchmarks.misty_deadline_contract import adapter
    adapter.Controller = partial(Controller, early_king_guard=True)
    if args.large_tree:
        from benchmarks.misty_tree_capacity.configuration import configure
        adapter.configure = lambda sf: configure(sf, args.source, deep=True, large=True)
    else:
        from benchmarks.misty_resolve_throughout.configuration import configure
        adapter.configure = lambda sf: configure(sf, enabled=True)
    sys.argv = [adapter.__file__, *[x for x in rest if x not in
        ('--idle-belief-budget', '--resolve-throughout', '--coalesced-kluss')]]
    if args.local_portable:
        from benchmarks.misty_hidden_captor.integration import portable_read
        with patch.object(Path, 'read_text', portable_read):
            adapter.main()
    else:
        adapter.main()


if __name__ == '__main__':
    main()

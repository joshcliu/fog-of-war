"""Explicit --large-tree candidate; ordinary calls delegate to the frozen parent.

Requires the separately hashed refinement overlay. This entrypoint is prepared
for subsequent safety testing; private-position diagnostics do not admit games.
"""
import argparse
import os
from pathlib import Path
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def main():
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument('--large-tree', action='store_true')
    args, rest = parser.parse_known_args()
    original = ROOT/'benchmarks/misty_deep_refinement/adapter.py'
    if not args.large_tree:
        os.execv(sys.executable, [sys.executable, str(original), *rest])
    if '--deep-refinement' in rest:
        raise ValueError('--large-tree already includes deeper refinement')
    from benchmarks.misty_deep_refinement import adapter, configuration
    from benchmarks.misty_tree_capacity.configuration import configure
    def larger(stockfish, source, *, descendants, refinement):
        assert descendants and refinement
        return configure(stockfish, source, deep=True, large=True)
    sys.argv = [str(original), '--deep-refinement', *rest]
    with patch.object(configuration, 'configure', larger):
        adapter.main()


if __name__ == '__main__':
    main()

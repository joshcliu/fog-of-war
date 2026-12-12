"""Mac diagnostic shim: replace only unavailable /proc virtual-size telemetry."""
import argparse
from pathlib import Path
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]


def main():
    p = argparse.ArgumentParser(add_help=False)
    p.add_argument('--entrypoint', choices=['parent', 'candidate'], required=True)
    a, rest = p.parse_known_args()
    assert sys.platform == 'darwin'
    if a.entrypoint == 'parent':
        from benchmarks.misty_idle_budget import adapter
    else:
        from benchmarks.misty_balanced_roots import adapter
    original = Path.read_text
    def read(path, *args, **kwargs):
        return '0' if str(path) == '/proc/self/statm' else original(path, *args, **kwargs)
    sys.argv = [adapter.__file__, *rest]
    with patch.object(Path, 'read_text', read):
        adapter.main()


if __name__ == '__main__':
    main()

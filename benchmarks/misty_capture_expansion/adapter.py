"""Default-off capture-expansion experiment on the exact combined parent."""
import argparse
import os
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))


def main():
    p=argparse.ArgumentParser(add_help=False,allow_abbrev=False)
    p.add_argument('--capture-expansion',action='store_true');a,rest=p.parse_known_args()
    if a.capture_expansion:
        required=('--seed-once','--correctness-plan','--correctness-arm','--catastrophe-shortcircuit',
            '--bounded','--king-guard','--deadline-contract','--coalesced-kluss',
            '--resolve-throughout','--idle-belief-budget')
        if not all(f in rest for f in required):raise ValueError('Complete combined parent required')
        if rest[rest.index('--correctness-arm')+1:][:1]!=['combined']:raise ValueError('Combined arm required')
        from benchmarks.misty_resolve_throughout import configuration
        original=configuration.configure
        def configure(stockfish,enabled=False):
            result=original(stockfish,enabled=enabled)
            import fow_rust
            assert hasattr(fow_rust.EqEngine,'capture_probe_summary')
            # Parent configuration deliberately clears FOW_* variables first.
            os.environ['FOW_CAPTURE_EXPANSION']='1'
            return result
        configuration.configure=configure
    from benchmarks.misty_catastrophe_shortcircuit import combined_adapter
    sys.argv=[combined_adapter.__file__,*rest];combined_adapter.main()


if __name__=='__main__':main()

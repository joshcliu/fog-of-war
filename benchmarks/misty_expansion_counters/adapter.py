"""Opt-in expansion statistics on the explicitly selected combined release."""
import argparse
import os
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))


def main():
    parser=argparse.ArgumentParser(add_help=False,allow_abbrev=False)
    parser.add_argument('--expansion-statistics',action='store_true')
    args,rest=parser.parse_known_args()
    if args.expansion_statistics:
        required=('--seed-once','--correctness-plan','--correctness-arm',
            '--catastrophe-shortcircuit','--bounded','--king-guard','--deadline-contract',
            '--coalesced-kluss','--resolve-throughout','--idle-belief-budget')
        if not all(flag in rest for flag in required):
            raise ValueError('Expansion statistics requires the registered combined parent')
        if rest[rest.index('--correctness-arm')+1:][:1] != ['combined']:
            raise ValueError('Expansion statistics requires combined correctness')
        from benchmarks.misty_resolve_throughout import configuration
        original=configuration.configure
        def configure(stockfish,enabled=False):
            result=original(stockfish,enabled=enabled)
            import fow_rust
            assert hasattr(fow_rust.EqEngine,'expansion_statistics_summary')
            os.environ['FOW_EQ_EXPANSION_STATS']='1'
            return result
        configuration.configure=configure
    from benchmarks.misty_catastrophe_shortcircuit import combined_adapter as parent
    sys.argv=[parent.__file__,*rest]
    parent.main()


if __name__=='__main__':main()

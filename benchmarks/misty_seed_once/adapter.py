"""Explicit experimental initialization fix on the frozen Idle Budget policy."""
import argparse
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))


def parse_options(argv=None):
    # The downstream controller owns --seed. Prefix matching would consume it
    # as --seed-once before parse_known_args can pass it to that controller.
    p=argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    p.add_argument('--seed-once',action='store_true')
    p.add_argument('--correctness-plan',type=Path)
    p.add_argument('--correctness-arm',choices=('seed','combined'))
    return p.parse_known_args(argv)


def main():
    a,rest=parse_options()
    parent=ROOT/'benchmarks/misty_idle_budget/adapter.py'
    if not a.seed_once:
        os.execv(sys.executable,[sys.executable,str(parent),*rest])
    if not a.correctness_plan or not a.correctness_arm or '--idle-belief-budget' not in rest:
        raise ValueError('Seed-once requires the registered build and Idle Budget base')
    plan=json.loads(a.correctness_plan.read_text());spec=plan['arms'][a.correctness_arm]
    build=ROOT/spec['build']
    sys.path[:0]=[str(build/'native'),str(build/'source/src')]
    from benchmarks.misty_resolve_throughout import configuration
    original=configuration.configure
    def configure(stockfish,enabled=False):
        result=original(stockfish,enabled=enabled)
        import fow_rust.fow_rust as native
        import fow_chess.cfr.gt_cfr as solver
        # Check the real wire adapter, not only the separately imported probe.
        assert Path(native.__file__).resolve().is_relative_to((build/'native').resolve())
        assert Path(solver.__file__).resolve().is_relative_to((build/'source/src').resolve())
        os.environ['FOW_EQ_SEED_ONCE']='1'
        if spec['combined']:os.environ['FOW_EQ_CF_REACH']='1'
        return result
    configuration.configure=configure
    from benchmarks.misty_idle_budget import adapter
    sys.argv=[str(parent),*rest];adapter.main()


if __name__=='__main__':main()

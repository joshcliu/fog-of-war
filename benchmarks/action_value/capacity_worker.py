"""Qualify the isolated capacity-aware collector using unchanged source games."""
import argparse
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from benchmarks.stateful_actions import worker
from benchmarks.action_value.capacity_client import Actor

if __name__=='__main__':
    parser=argparse.ArgumentParser(add_help=False)
    parser.add_argument('--arm',choices=('frozen','capacity'),required=True)
    args,remaining=parser.parse_known_args()
    if args.arm=='capacity':worker.Actor=Actor
    sys.argv=[sys.argv[0],*remaining]
    worker.main()

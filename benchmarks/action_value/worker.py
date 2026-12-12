"""Unchanged qualified collection followed by an explicit private feature export."""
import argparse
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from benchmarks.stateful_actions.worker import main as collect
from benchmarks.action_value.storage import read
from benchmarks.private_checkpoint.study import save

def main():
    # Collection owns all actor lifetimes and preserves the original evidence.
    collect()
    ap=argparse.ArgumentParser();ap.add_argument('--output',type=Path,required=True);ap.add_argument('--stage',required=True)
    args,_=ap.parse_known_args()
    result=read(args.output/'result.json')
    if args.stage=='parent' and result['eligible']:
        from benchmarks.action_value.features import extract,privacy_contract
        parent=read(args.output/'parent.json')
        save(args.output/'features.json',extract(parent))
        save(args.output/'feature-privacy.json',privacy_contract(parent))

if __name__=='__main__':main()

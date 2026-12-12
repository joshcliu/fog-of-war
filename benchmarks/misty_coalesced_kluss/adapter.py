"""Opt-in exact KLUSS scan optimization on the frozen V7 decision policy."""
import argparse
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from benchmarks.misty_deadline_contract import adapter as parent


def main():
    p=argparse.ArgumentParser(add_help=False);p.add_argument('--coalesced-kluss',action='store_true')
    a,rest=p.parse_known_args()
    if a.coalesced_kluss:
        if not all(f in rest for f in ('--bounded','--king-guard','--deadline-contract')):
            raise ValueError('coalesced scan requires the declared V7 controller')
        # No environment toggle: configure() clears experimental env variables.
        import fow_bounded
        fow_bounded.ENABLE_COALESCED_KLUSS=True
    sys.argv=[str(ROOT/'benchmarks/misty_deadline_contract/adapter.py'),*rest]
    parent.main()

if __name__=='__main__':main()

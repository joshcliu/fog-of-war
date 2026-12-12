"""Compare the unchanged fixed-work controller with CPU sampling on/off."""
import argparse
import json
from pathlib import Path
import runpy
import sys
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from benchmarks.misty_pc_profile.sampler import Sampler

def main():
    p=argparse.ArgumentParser(add_help=False);p.add_argument('--profiler',required=True)
    p.add_argument('--profile-output',type=Path,required=True);a,rest=p.parse_known_args()
    sampler=Sampler(a.profiler)
    sys.argv=[str(ROOT/'benchmarks/misty_coalesced_kluss/fixed_probe.py'),*rest]
    try:
        sampler.begin()
        try:runpy.run_module('benchmarks.misty_coalesced_kluss.fixed_probe',run_name='__main__')
        finally:sampler.end()
        snapshot=sampler.snapshot();assert snapshot['samples'] and not snapshot['dropped']
        a.profile_output.write_text(json.dumps(snapshot)+'\n')
    finally:sampler.close()

if __name__=='__main__':main()

"""Full-controller fixed-work identity while publishing complete checkpoints."""
import argparse
import json
from pathlib import Path
import runpy
import sys
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))

def main():
    p=argparse.ArgumentParser(add_help=False);p.add_argument('--stockfish',required=True)
    p.add_argument('--publication-output',type=Path,required=True);a,rest=p.parse_known_args()
    from benchmarks.misty_deadline_contract.adapter import configure
    configure(a.stockfish)
    import fow_bounded
    from benchmarks.misty_supervised.publication import install
    events=[];install(fow_bounded,events.append)
    sys.argv=[str(ROOT/'benchmarks/misty_coalesced_kluss/fixed_probe.py'),*rest,'--stockfish',a.stockfish]
    runpy.run_module('benchmarks.misty_coalesced_kluss.fixed_probe',run_name='__main__')
    assert any(e['stage']=='search_policy' for e in events),'No intermediate policy publication'
    assert any(e['stage']!='search_policy' for e in events),'No extracted/guarded publication'
    a.publication_output.write_text(json.dumps(events,indent=2)+'\n')

if __name__=='__main__':main()

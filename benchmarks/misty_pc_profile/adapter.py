"""CPU sampling around frozen V8; no changes to game decisions or native build."""
import argparse
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from benchmarks.misty_pc_profile.sampler import Sampler,metadata
from benchmarks.misty_native_timing_v3.trace import sample,delta

def main():
    p=argparse.ArgumentParser(add_help=False)
    p.add_argument('--profiler',required=True);p.add_argument('--trace',type=Path,required=True)
    p.add_argument('--stockfish',required=True);a,rest=p.parse_known_args()
    from benchmarks.misty_deadline_contract import adapter as frozen
    frozen.configure(a.stockfish)
    import fow_bounded
    fow_bounded.ENABLE_COALESCED_KLUSS=True
    profiler=Sampler(a.profiler)
    a.trace.with_suffix('.runtime.json').write_text(json.dumps(metadata(),indent=2)+'\n')
    original=frozen.Controller.play
    try:
        with a.trace.open('x') as out:
            def play(controller,*args,**kwargs):
                before=sample();profiler.begin()
                try: move,row=original(controller,*args,**kwargs)
                finally: profiler.end()
                row['diagnosticResources']=delta(before,sample())
                out.write(json.dumps(dict(ply=row['ply'],resources=row['diagnosticResources'],
                    profile=profiler.snapshot(),strengthEvidence=False))+'\n');out.flush()
                return move,row
            frozen.Controller.play=play
            sys.argv=[str(ROOT/'benchmarks/misty_deadline_contract/adapter.py'),*rest,'--stockfish',a.stockfish]
            frozen.main()
    finally:profiler.close()

if __name__=='__main__':main()

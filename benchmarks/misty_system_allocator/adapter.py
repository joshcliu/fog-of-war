"""Explicit opt-in allocator candidate; the default executes the frozen V8 bot."""
import argparse
import json
import os
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))

def main():
    p=argparse.ArgumentParser(add_help=False);p.add_argument('--system-allocator',action='store_true')
    a,rest=p.parse_known_args()
    if not a.system_allocator:
        m=json.loads((ROOT/'results/sketch5-misty-coalesced-kluss-2026-11-02-v8/installation-manifest.json').read_text())
        os.execv(m['python'],[m['python'],str(ROOT/'benchmarks/misty_coalesced_kluss/adapter.py'),*rest])
    import fow_rust
    if fow_rust.research_allocator()!='system':raise ValueError('Wrong native allocator binary')
    from benchmarks.misty_coalesced_kluss import adapter
    sys.argv=[str(Path(adapter.__file__)),*rest];adapter.main()

if __name__=='__main__':main()

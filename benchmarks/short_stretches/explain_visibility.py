from pathlib import Path
import json,sys
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from benchmarks.short_stretches.explain_fit import describe
from benchmarks.compute_slot import compute_slot
if __name__=='__main__':
    with compute_slot('review observation visibility, closed test examples'):
        with (ROOT/'results/local-short-stretch-visibility-review-2026-11-17-v1.json').open('x') as f:json.dump(describe(),f,indent=2)

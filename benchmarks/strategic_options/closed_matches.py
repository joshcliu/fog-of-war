"""Independently regrade the uniform search tournament under the two-stage action contract."""
from pathlib import Path
import sys
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.compute_slot import compute_slot
from benchmarks.strategic_options import match_review
from benchmarks.strategic_options.two_stage import checker
from benchmarks.submission_composition.study import read


if __name__=='__main__':
    path=Path(sys.argv[1]);plan=read(path)
    lib=ROOT/'results/local-strategic-options-fast-2026-11-17-v1/fast-options.so'
    verify=checker(ROOT/plan['output']/'option/package',lib)
    with compute_slot('independently check the population tournament with complete private action histories'):
        with patch.object(match_review,'audited_result',verify):
            match_review.main(path)

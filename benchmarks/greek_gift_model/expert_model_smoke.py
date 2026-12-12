"""Exercise v7's real placement service on two full private prefixes, before Linux fork qualification."""
from contextlib import ExitStack
import os
from pathlib import Path
import sys

from benchmarks.compute_slot import compute_slot
from benchmarks.greek_gift_model.build_expert_forks import build
from benchmarks.greek_gift_model.expert_choice_study import ROOT, replay_private_prefix
from benchmarks.greek_gift_model.prepare_defense import OUT, hash_file, read, save
from benchmarks.v6_forced_pairs.family import lab

def main():
    study = ROOT/".build/v7-expert-forks-mac-2026-11-22-v1"
    study.mkdir(exist_ok=False)
    frozen = ROOT/"results/sketch5-v6-tactical-sampler-games-2026-11-21-v1"
    build(frozen/"sources",study)
    os.environ.update(FOW_TACTICAL32="tactical", FOW_STREAMED_SEARCH="0", FOW_PRIOR_MODEL=str(frozen/"model"),
                      FOW_PRIOR_SCRIPT=str(ROOT/"benchmarks/v6_tactical_sampler/server.py"),
                      FOW_PRIOR_PYTHON=sys.executable, OMP_NUM_THREADS="1", MKL_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1")
    rows = []
    for case in read(OUT/"expert-choice-forks-roster.json")["cases"][:2]:
        with ExitStack() as scope:
            game,seats,prefix = replay_private_prefix(dict(stockfish="reference/assets/stockfish14"),case,study/"brain",8,scope)
            scores = [lab(seat.workers[0],"LABMODELREPLAY") for seat in seats]
            assert all(r["events"]>5 and r["probes"]>=2 for r in scores)
            rows.append(dict(id=case["id"],side=case["side"],ply=case["ply"],models=scores,
                             lastNative=prefix[-1]["choice"], prefixHash=hash_file(OUT/"expert-choice-forks-roster.json")))
    save(OUT/"expert-model-replay-smoke.json",dict(platform=sys.platform,brain=hash_file(study/"brain"),rows=rows))
    print(rows)


if __name__ == "__main__":
    with compute_slot("Exercise the v7 fork worker's private model reconstruction on Mac"):
        main()

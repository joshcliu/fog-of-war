"""Run the exact reply-scoring optimization through fresh private histories and matches."""
import argparse
from functools import partial
import os
from pathlib import Path
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
from benchmarks.live_belief import matches
from benchmarks.misty_goal_roster import match as roster
from benchmarks.search_value_checkpoint import study as prior
from benchmarks.strategic_options import history_games as study
from benchmarks.strategic_options import reply_throughput
from benchmarks.strategic_options.games import activation
from benchmarks.submission_composition.study import read


def build(plan, out):
    reference = ROOT / plan["referenceStudy"]
    library = reply_throughput.build(reference / "after.cpp", out)
    report = reply_throughput.compare(out / "engineering", reference / "after.so", library, plan["developmentFixtures"])
    assert report["passed"], "Exact reply scoring did not clear the Linux throughput gate"
    with patch.object(study, "compile_model", return_value=library):
        return study.build(plan, out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--game", type=int)
    args = parser.parse_args()
    plan = read(args.plan)
    os.environ.update(OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1", CUDA_VISIBLE_DEVICES="")
    if args.game is None:
        def qualify(p, out):
            (out / "engineering").mkdir()
            return build(p, out)
        matches.run(plan, args.plan.resolve(), "option", study.ARCHIVE, qualify, lambda rows: study.summarize(plan, rows))
    else:
        arm = plan["games"][args.game]["arm"]
        verify = partial(study.validate, ROOT / plan["output"] / arm / "package", arm)
        with patch.object(roster, "closed_audit", verify), patch.object(prior, "activation",
                lambda rows, label: activation(rows, "option" if label == "uniform" else label)):
            prior.game(plan, args.game)

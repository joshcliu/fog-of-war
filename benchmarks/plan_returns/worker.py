"""Run one registered terminal game, changing only the designated acting seat."""
import argparse
from pathlib import Path
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
from benchmarks.correction_returns import branch
from benchmarks.submission_composition.study import read, save


def run(plan, case, job, directory):
    ordinary = branch.Actor

    def actor(settings, side, seed, folder, admission):
        if side != case["side"] or job["option"] < 0:
            return ordinary(settings, side, seed, folder, admission)
        command = [str((ROOT/plan["nativePython"]).resolve()), "-I", "-S", "-B",
                   str(ROOT/"benchmarks/plan_returns/actor.py"), "--payload", str(ROOT/plan["payload"]),
                   "--encoder", str(ROOT/plan["encoder"]), "--experts", str(ROOT/plan["experts"]),
                   "--origin", str(case["ply"]), "--option", str(job["option"]),
                   "--seed", str(seed), "--metrics", str(folder/"metrics.jsonl")]
        return branch.ResolveActor(command, side, folder, admission)

    # Scoped to this single game's interpreter. Retain the pinned referee and native defender.
    with patch.object(branch, "Actor", actor):
        return branch.run(plan, case, job, directory)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("plan", type=Path)
    parser.add_argument("job", type=Path)
    args = parser.parse_args()
    plan, job = read(args.plan), read(args.job)
    result = run(plan, plan["cases"][str(job["parent"])], job, args.job.parent)
    save(args.job.parent/"result.json", result)

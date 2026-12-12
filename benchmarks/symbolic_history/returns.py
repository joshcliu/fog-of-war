"""Compare terminal outcomes of three emergency policies on identical private histories."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
import numpy as np
from benchmarks.branch_iteration.audit_planner_returns import wire_check
from benchmarks.compute_slot import compute_slot
from benchmarks.continual_search import startup_admission
from benchmarks.continuation_value import worker_v3
from benchmarks.correction_returns import branch
from benchmarks.correction_returns.study import execution, hardware, pins, roster_pins, verify
from benchmarks.full_belief.twin_remainder import one_start
from benchmarks.misty_issue_combination.parallel_remainder import schedule
from benchmarks.opponent_portfolio.review import viewrpc
from benchmarks.submission_composition.study import read, save


def compare(plan, root):
    receipts, matrix = {}, {}
    sources, errors = Counter(), Counter()
    for job in plan["jobs"]:
        case = plan["cases"][str(job["parent"])]
        folder = root / f"branch-{job['index']:04d}"
        result = read(folder / "result.json")
        sources.update(wire_check(plan, root, job))
        k = (job["parent"], job["opponent"], job["repeat"])
        assert receipts.setdefault(k, result["receipt"]) == result["receipt"]
        key = (*k, case["actions"][job["action"]])
        assert key not in matrix
        matrix[key] = {"1-0": float(case["side"] == "white"), "0-1": float(case["side"] == "black"),
                       "1/2-1/2": .5}[result["result"]]
        for side in ("white", "black"):
            for req, reply in viewrpc(folder / side):
                if req.get("op") == "play" and reply["row"].get("error"):
                    errors[str(reply["row"]["error"])] += 1
    totals = defaultdict(Counter)
    differences = {"plain": [], "sight": []}
    by_case = {}
    for case in plan["cases"].values():
        scores = {}
        for opponent in plan["opponents"]:
            scores[opponent] = {m: sum(matrix[case["index"], opponent, rep, move]
                                       for rep in range(plan["repeats"])) for m, move in case["picks"].items()}
            totals[opponent].update(scores[opponent])
        for baseline in differences:
            differences[baseline].append(sum(row["history"] - row[baseline] for row in scores.values()) /
                                         (plan["repeats"] * len(scores)))
        by_case[case["id"]] = scores
    n = len(by_case)
    rng = np.random.default_rng(plan["seedBase"] + 93)
    draws = rng.integers(n, size=(20000, n))
    intervals = {k: np.quantile(np.asarray(gains)[draws].mean(axis=1), [.025, .975]).tolist()
                 for k, gains in differences.items()}
    passed = not errors and all(v[0] > 0 for v in intervals.values()) and all(
        row["history"] > row[k] for row in totals.values() for k in differences)
    return dict(completed=len(matrix), families=n, perOpponent=n * plan["repeats"], points=dict(totals),
                gains={k: sum(v)/n for k, v in differences.items()}, pairedOpening95=intervals, byCase=by_case,
                verifiedPlies=sum(sources.values()), sources=sources, internalErrors=errors, qualifiesForScreen=passed)


def run(path, plan):
    out = ROOT / plan["output"]
    with compute_slot(plan["id"]) as lock:
        expected = {**pins(plan), **roster_pins(plan)}
        verify(expected)
        out.mkdir(exist_ok=False)
        save(out / "protocol.json", plan)
        save(out / "pins.json", expected)
        hw = hardware(plan)
        execution.LANES = hw["lanes"]
        save(out / "hardware.json", hw)
        slots = out / "startup-slots"
        slots.mkdir()
        (slots / "0").touch(exist_ok=False)

        def play(index, lane):
            dest = out / f"branch-{index:04d}"
            dest.mkdir(exist_ok=False)
            cmd = [ROOT / plan["python"], "-B", Path(__file__).resolve(), path, "--branch", str(index)]
            rec = execution.run_logged(cmd, dest / "execution", lane, timeout=plan["branchWallSeconds"], slot_fd=lock)
            return dict(index=index, ok=rec["returncode"] == 0 and read(dest / "result.json")["status"] == "complete")

        def publish(row):
            with (out / "progress.jsonl").open("a") as stream:
                stream.write(json.dumps(row) + "\n")

        try:
            pilots = plan["pilots"]
            for indices in (pilots, [j["index"] for j in plan["jobs"] if j["index"] not in pilots]):
                done = schedule(indices, hw["lanes"][:len(indices)], play, publish)
                assert len(done) == len(indices) and all(r["ok"] for r in done)
                if indices == pilots:
                    for i in pilots:
                        wire_check(plan, out, plan["jobs"][i])
                    for opp in plan["opponents"]:
                        r = [read(out / f"branch-{i:04d}" / "result.json")["receipt"] for i in pilots
                             if plan["jobs"][i]["opponent"] == opp]
                        assert len(r) >= 2 and all(x == r[0] for x in r)
                    save(out / "pilots.json", done)
            starts = startup_admission.audit(sorted(out.glob("branch-*/*/startup.jsonl")), 1)
            assert starts["initializations"] == 2 * len(plan["jobs"])
            review = compare(plan, out)
            verify(expected)
            save(out / "review.json", dict(review, startups=starts))
        except BaseException as exc:
            save(out / "failure.json", dict(error=repr(exc)))
            raise


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("plan", type=Path)
    p.add_argument("--branch", type=int)
    args = p.parse_args()
    path = args.plan.resolve()
    plan = read(path)
    if args.branch is None:
        run(path, plan)
    else:
        j = plan["jobs"][args.branch]
        assert j["index"] == args.branch
        dest = ROOT / plan["output"] / f"branch-{args.branch:04d}"
        with patch.object(worker_v3, "startup_slot", one_start), patch.object(branch, "startup_slot", one_start):
            save(dest / "result.json", branch.run(plan, plan["cases"][str(j["parent"])], j, dest))

"""Run only never-started twin interventions, with serial engine construction."""
import argparse
from collections import Counter
from contextlib import contextmanager
import json
from pathlib import Path
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
from benchmarks.branch_iteration.audit_planner_returns import wire_check
from benchmarks.compute_slot import compute_slot
from benchmarks.continual_search import startup_admission
from benchmarks.continuation_value import worker_v3
from benchmarks.correction_returns import branch
from benchmarks.correction_returns.study import execution, hardware, pins, roster_pins, verify
from benchmarks.misty_issue_combination.parallel_remainder import schedule
from benchmarks.submission_composition.study import read, save, sha


@contextmanager
def one_start(directory, count, log, label, timeout=300.):
    assert count == 2
    with startup_admission.startup_slot(directory, 1, log, label, timeout=timeout):
        yield


def remaining(plan):
    original = read(ROOT / plan["parentProtocol"])
    assert plan["jobs"] == original["jobs"] and plan["cases"] == original["cases"]
    old = ROOT / original["output"]
    progress = [json.loads(line) for line in (old / "progress.jsonl").read_text().splitlines()]
    archived = read(ROOT / plan["stopAudit"])
    started = {r["index"] for r in progress}
    assert started == {int(g.name.split("-")[1]) for g in old.glob("branch-*")}
    assert sorted(started) == sorted(archived["failed"] + archived["completed"])
    assert [r["index"] for r in progress if not r["ok"]] == archived["failed"] == [66]
    assert set(plan["unstarted"]) == set(range(len(original["jobs"]))) - started
    assert plan["unstarted"] == archived["unstarted"] and len(plan["unstarted"]) == 442
    return plan["unstarted"]


def execute(path, plan):
    root = ROOT / plan["output"]
    with compute_slot(plan["id"]) as fd:
        roster = remaining(plan)
        frozen = {**pins(plan), **roster_pins(plan)}
        verify(frozen)
        root.mkdir(exist_ok=False)
        save(root / "protocol.json", plan)
        save(root / "pins.json", frozen)
        hw = hardware(plan)
        execution.LANES = hw["lanes"]
        save(root / "hardware.json", hw)
        slots = root / "startup-slots"
        slots.mkdir()
        (slots / "0").touch(exist_ok=False)

        def play(index, lane):
            dest = root / f"branch-{index:04d}"
            dest.mkdir(exist_ok=False)
            cmd = [ROOT / plan["python"], "-B", Path(__file__).resolve(), path, "--branch", str(index)]
            res = execution.run_logged(cmd, dest / "execution", lane, timeout=plan["branchWallSeconds"], slot_fd=fd)
            return dict(index=index, ok=res["returncode"] == 0 and read(dest/"result.json")["status"] == "complete")

        def publish(row):
            with (root / "progress.jsonl").open("a") as stream:
                stream.write(json.dumps(row) + "\n")

        try:
            pilots = plan["pilots"]
            for indices in (pilots, [i for i in roster if i not in pilots]):
                done = schedule(indices, hw["lanes"][:len(indices)], play, publish)
                assert len(done) == len(indices) and all(r["ok"] for r in done)
                if indices == pilots:
                    for i in pilots:
                        wire_check(plan, root, plan["jobs"][i])
                    startup_admission.audit(sorted(root.glob("branch-*/*/startup.jsonl")), 1)
                    save(root / "pilots.json", done)
            outcomes = Counter()
            for i in roster:
                outcomes.update(wire_check(plan, root, plan["jobs"][i]))
            starts = startup_admission.audit(sorted(root.glob("branch-*/*/startup.jsonl")), 1)
            assert starts["initializations"] == 2 * len(roster) and starts["maximumConcurrentStartup"] == 1
            verify(frozen)
            save(root / "review.json", dict(completed=len(roster), verifiedPlies=sum(outcomes.values()),
                                            decisions=outcomes, startups=starts, eligibleForPromotion=False))
        except BaseException as exc:
            save(root / "failure.json", dict(error=repr(exc)))
            raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("plan", type=Path)
    parser.add_argument("--branch", type=int)
    args = parser.parse_args()
    path = args.plan.resolve()
    plan = read(path)
    if args.branch is None:
        execute(path, plan)
    else:
        index = args.branch
        assert index in plan["unstarted"]
        j = plan["jobs"][index]
        assert j["index"] == index
        dest = ROOT / plan["output"] / f"branch-{index:04d}"
        with patch.object(worker_v3, "startup_slot", one_start), patch.object(branch, "startup_slot", one_start):
            save(dest / "result.json", branch.run(plan, plan["cases"][str(j["parent"])], j, dest))

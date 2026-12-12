"""Run the discovery stage only. Later families stay sealed until qualified."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys
import threading

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.belief_value.data import read, save, sha
from benchmarks.compute_slot import compute_slot
from benchmarks.continuation_value.study_v3 import hardware
from benchmarks.guard_monotonic_games import run as execution


def pins(plan):
    expected = dict(plan["hashes"], **plan["remoteHashes"])
    payload = ROOT / plan["payload"]
    for name, item in read(payload / "package-manifest.json")["files"].items():
        expected[str((payload / name).relative_to(ROOT))] = item["sha256"]
    roster = read(ROOT / plan["rosterPlan"])
    for name, digest in roster["frozenOpponentFiles"].items():
        if name.startswith("benchmarks/"):
            expected[str(Path(roster["opponentCheckout"]) / name)] = digest
    installation = read(ROOT / roster["manifest"])
    for name, digest in installation["expectedFilesSha256"].items():
        if name.startswith(".build/"):
            expected[name] = digest
    return expected


def verify(expected):
    for name, digest in expected.items():
        assert sha(ROOT / name) == digest, name


def aggregate(rows):
    complete = [r for r in rows if r.get("reason") == "complete paired values"]
    return dict(finished=len(rows), eligible=sum(r.get("status") == "eligible" for r in rows),
                paired=len(complete), teacherChanges=sum(r["changed"] for r in complete),
                ordinaryRerunChanges=sum(r["controlChanged"] for r in complete),
                teacherOnly=sum(r["changed"] and not r["controlChanged"] for r in complete),
                errors=[r for r in rows if "failure" in r])


def main(plan_path):
    plan = read(plan_path)
    selected = [c for c in plan["cases"] if c["split"] == "discovery"]
    assert len(selected) == 48 and len({c["seed"] for c in plan["cases"]}) == 96
    with compute_slot(plan["id"]) as lock_fd:
        folder = ROOT / plan["output"]
        folder.mkdir(exist_ok=False)
        save(folder / "protocol.json", plan)
        hashes = pins(plan)
        verify(hashes)
        save(folder / "pins.json", hashes)
        hw = hardware(plan)
        execution.LANES = hw["lanes"]
        save(folder / "hardware.json", hw)
        slots = folder / "startup-slots"
        slots.mkdir()
        for i in range(2):
            (slots / str(i)).touch(exist_ok=False)
        stop = threading.Event()
        count_lock = threading.Lock()
        todo = iter(selected)
        rows = []

        def lane(index):
            while True:
                with count_lock:
                    case = None if stop.is_set() else next(todo, None)
                if case is None:
                    return
                out = folder / case["id"]
                out.mkdir(exist_ok=False)
                command = [str(ROOT / plan["python"]), "-B",
                           str(ROOT / "benchmarks/search_corrections/parent.py"), str(plan_path), str(case["index"])]
                try:
                    job = execution.run_logged(command, out / "execution", index,
                                               timeout=plan["parentWallSeconds"], slot_fd=lock_fd)
                    if job["returncode"] != 0:
                        raise RuntimeError(f"parent exited with status {job['returncode']}")
                    result = read(out / "result.json")
                except Exception as exc:
                    stop.set()
                    result = dict(index=case["index"], failure=repr(exc))
                    save(out / "failure.json", result)
                with count_lock:
                    rows.append(result)
                    tmp = folder / "progress.tmp"
                    tmp.write_text(json.dumps(dict(**aggregate(rows), checkedAt=datetime.now(timezone.utc).isoformat())))
                    tmp.replace(folder / "progress.json")

        with ThreadPoolExecutor(hw["workers"]) as executor:
            for task in as_completed([executor.submit(lane, i) for i in range(hw["workers"])]):
                task.result()
        verify(hashes)
        stats = aggregate(rows)
        save(folder / "rows.json", sorted(rows, key=lambda r: r["index"]))
        assert stats["finished"] == len(selected) and not stats["errors"], "Stop; retain incomplete families"
        save(folder / "stage.json", dict(**stats, required=8, admitTerminalComparisons=stats["teacherChanges"] >= 8,
                                        strengthEstablished=False))
        print(json.dumps(stats), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--plan", type=Path, required=True)
    main(parser.parse_args().plan.resolve())

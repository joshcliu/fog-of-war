"""Replicate the single-decision Black intervention with the archived engine."""
import json
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.v8_black_board_rules import study as pilot


def summarize(rows, plan):
    rows = sorted(rows, key=lambda row: row["index"])
    assert [row["index"] for row in rows] == list(range(len(plan["origins"])))
    assert all(row["seed"] == origin["seed"] for row, origin in zip(rows, plan["origins"]))
    metrics = pilot.parent.summary(rows, plan)
    interval = metrics["paired95"]
    metrics["qualifyForBlackMatch"] = bool(
        metrics["pairedDecisions"] >= plan["minimumPairs"] and interval
        and interval[0] > 0 and not metrics["forfeits"])
    metrics["pointsGainedPerStartedOrigin"] = (metrics["defense"] - metrics["original"]) / len(rows)
    metrics["byOpening"] = {}
    for key, prescribed in (("natural", False), ("prescribed", True)):
        subset = [row for row in rows if bool(plan["origins"][row["index"]]["opening"]) == prescribed]
        group = pilot.parent.summary(subset, plan)
        del group["qualifyForBlackMatch"]
        metrics["byOpening"][key] = group
    return metrics


def run(plan, path):
    assert pilot.forks.state() == 1
    for name, checksum in (plan["remoteHashes"] | plan["hashes"]).items():
        assert pilot.shared.sha(ROOT / name) == checksum, name
    out = ROOT / plan["output"]
    out.mkdir(exist_ok=False)
    shutil.copyfile(path, out / "protocol.json")
    shutil.copy2(ROOT / plan["archivedBrain"], out / "brain")
    binary = pilot.shared.sha(out / "brain")
    assert binary == plan["remoteHashes"][plan["archivedBrain"]]
    pilot.shared.save(out / "build.json", dict(binary=binary, copiedFrom=plan["archivedBrain"]))
    allocation = pilot.shared.hardware(plan["resources"], len(plan["origins"]))
    lanes = pilot.shared.bounded.LANES = allocation["lanes"]
    pilot.shared.save(out / "allocation.json", allocation)
    for stage, indices in (("qualification", [0]), ("forks", range(len(plan["origins"])))):
        def worker(index, lane):
            dest = out / stage / str(index)
            dest.mkdir(parents=True, exist_ok=False)
            command = [sys.executable, "-Bu", pilot.__file__, str(path), stage, str(index)]
            proc = pilot.shared.bounded.run_logged(command, dest/"worker", lane, timeout=3600)
            if proc["returncode"]:
                raise RuntimeError((dest/"worker/stderr.txt").read_text()[-1800:])
            return dict(ok=True, row=pilot.forks.read(dest/"receipt.json"))

        def publish(entry):
            with (out/(stage+"-closed.jsonl")).open("a") as stream:
                print(json.dumps(entry), file=stream)

        receipts = pilot.shared.schedule(indices, lanes, worker, publish)
        if len(receipts) != len(indices) or any(not item["ok"] for item in receipts):
            pilot.shared.save(out/"failure.json", dict(stage=stage, errors=[r for r in receipts if not r["ok"]]))
            raise RuntimeError("Incomplete " + stage)
        if stage == "forks":
            pilot.shared.save(out/"result.json", summarize([item["row"] for item in receipts], plan))


if __name__ == "__main__":
    path = Path(sys.argv[1]).resolve()
    plan = pilot.forks.read(path)
    with pilot.forks.compute_slot(plan["id"]):
        run(plan, path)

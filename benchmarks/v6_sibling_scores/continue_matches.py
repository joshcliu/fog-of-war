"""Admit the eight completed safety receipts, then run only the original normal fixtures."""
import gzip
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.v6_sibling_scores import linux


def verify_files(hashes):
    for filename, expected in hashes.items():
        if linux.shared.sha(ROOT / filename) != expected:
            raise ValueError(f"Changed study input: {filename}")


def audit_safety(plan, original):
    rows = []
    fixtures = linux.fixtures(plan, "safety")
    if {p.name for p in (original / "safety").iterdir()} != {s["id"] for s in fixtures}:
        raise ValueError("Unexpected safety slots")
    for spec in fixtures:
        folder = original / "safety" / spec["id"]
        row = linux.read(folder / "score.json")
        with gzip.open(folder / "replay.json.gz", "rt") as stream:
            replay = json.load(stream)
        linux.audit_replay(replay, plan["safetyClock"])
        points = {"1/2-1/2": .5, "1-0": float(spec["color"] == "white"),
                  "0-1": float(spec["color"] == "black")}
        assert row["points"] == points[replay["result"]]
        assert row["reason"] == replay["reason"] and row["plies"] == len(replay["frames"]) - 1
        assert not replay.get("failedSide") and not row["failedSide"]
        assert row["seats"][spec["color"]]["maxCumulativeEngineCalls"] > 0
        rows.append(row)
    return linux.summarize(plan, "safety", rows)


def run(amendment):
    assert linux.state() == 1
    verify_files(amendment["hashes"] | amendment["safetyPins"])
    protocol = ROOT / amendment["originalProtocol"]
    plan = linux.read(protocol)
    original = ROOT / plan["output"]
    verify_files(plan["hashes"] | plan["remoteHashes"] | linux.read(original / "binaries.json"))
    assert (original / "protocol.json").read_bytes() == protocol.read_bytes()
    if (original / "match").exists() or (original / "match-fixtures.json").exists():
        raise RuntimeError("Original normal games already present; refusing continuation")
    dest = ROOT / amendment["output"]
    dest.mkdir(exist_ok=False)
    linux.shared.save(dest / "safety-summary.json", audit_safety(plan, original))
    alloc = linux.shared.hardware(plan["resources"], plan["resources"]["maximumWorkers"])
    linux.shared.save(dest / "allocation.json", alloc)
    lanes = linux.shared.bounded.LANES = alloc["lanes"]
    roster = linux.fixtures(plan, "match")
    assert len(roster) == len({s["id"] for s in roster}) == 100
    linux.shared.save(dest / "match-fixtures.json", roster)

    def worker(spec, lane):
        folder = dest / "match" / spec["id"]
        folder.mkdir(parents=True, exist_ok=False)
        linux.shared.save(folder / "spec.json", spec)
        receipt = linux.shared.bounded.run_logged(
            [sys.executable, "-Bu", linux.__file__, protocol, folder],
            folder / "worker", lane, timeout=3600)
        if receipt["returncode"]:
            raise RuntimeError((folder / "worker/stderr.txt").read_text()[-1600:])
        return dict(ok=True, result=linux.read(folder / "score.json"))

    def publish(envelope):
        with (dest / "closed.jsonl").open("a") as out:
            print(json.dumps(envelope), file=out)

    envelopes = linux.shared.schedule(roster, lanes, worker, publish)
    if not all(row["ok"] for row in envelopes):
        raise RuntimeError("Worker error; recorded results are preserved")
    verify_files(linux.read(original / "binaries.json"))
    result = linux.summarize(plan, "match", [row["result"] for row in envelopes])
    linux.shared.save(dest / "match-summary.json", result)


if __name__ == "__main__":
    amendment = linux.read(Path(sys.argv[1]))
    with linux.compute_slot(amendment["id"]):
        run(amendment)

"""Resume the opening study after its collector stopped at the first returned safety score."""
import gzip
import json
from pathlib import Path
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.v6_opening_rollouts import study


def completed_safety(plan, tasks):
    original = ROOT / plan["safetySource"]
    if any((original / stage).exists() for stage in ("first", "second", "selection", "match")):
        raise RuntimeError("Earlier study already started normal-clock games")
    if tasks != study.read(original / "safety-fixtures.json") or len(tasks) != 8:
        raise RuntimeError("Safety fixtures differ from the original roster")
    rows = []
    for spec in tasks:
        dest = original / "safety" / spec["id"]
        row = study.read(dest / "score.json")
        game = json.loads(gzip.decompress((dest / "replay.json.gz").read_bytes()))
        assert game["id"] == spec["id"] and game[spec["color"]] == spec["arm"]
        assert spec == study.read(dest / "spec.json") == {k: row[k] for k in spec}
        assert study.read(dest / "receipt.json")["clock"] == plan["safetyClock"]
        study.audit_replay(game, plan["safetyClock"])
        points = 0.5 if game["result"] == "1/2-1/2" else float(
            (game["result"] == "1-0") == (spec["color"] == "white"))
        assert row["points"] == points and row["failedSide"] == game.get("failedSide")
        assert study.read(dest / "worker/execution.json")["returncode"] == 0
        rows.append(dict(row, ok=True, source=str(dest.relative_to(ROOT))))
    return rows


def run(path):
    plan = study.read(path)
    scheduler = study.shared.schedule

    def collect(tasks, lanes, play, publish):
        if tasks[0]["stage"] == "safety":
            rows = completed_safety(plan, tasks)
            for row in rows:
                publish(row)
            return rows

        def graded(spec, lane):
            return dict(play(spec, lane), ok=True)

        rows = scheduler(tasks, lanes, graded, publish)
        failures = [r for r in rows if not r["ok"]]
        if failures:
            raise RuntimeError(failures[0])
        return rows

    with study.compute_slot(plan["id"]), patch.object(study.shared, "schedule", collect):
        study.run(plan, path)


if __name__ == "__main__":
    run(Path(sys.argv[1]).resolve())


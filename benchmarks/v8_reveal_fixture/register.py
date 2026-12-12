"""Amend the qualification fixture, retaining the unplayed field and failed receipt."""
from pathlib import Path
import hashlib
import json
from benchmarks.v8_reveal_timing.register import JOB as PREVIOUS, ROOT, PLANS

HERE = Path(__file__).resolve().parent
JOB = PREVIOUS.removesuffix("-v1") + "-v2"


def register():
    old = PLANS / (PREVIOUS + ".json")
    plan = json.loads(old.read_bytes())
    stopped = ROOT / plan["output"]
    assert json.loads((stopped / "failure.json").read_bytes())["stage"] == "qualification"
    assert not (stopped / "forks-closed.jsonl").exists()
    plan.update(id=JOB, output="results/" + JOB, runner="benchmarks/v8_reveal_fixture/study.py",
                queuedAfter=PREVIOUS,
                amendment="V1's archived fixed-replay move f6e5 immediately exposes its king and the referee ends the game. Keep it as a mandatory terminal-exclusion fixture; use ply zero of the same transcript to qualify the full work and private-reply path. Identical engine, grants, qualification seed, 32 unplayed origins, clocks and outcome rule.")
    for path in (old, HERE / "register.py", HERE / "study.py"):
        plan["hashes"][str(path.relative_to(ROOT))] = hashlib.sha256(path.read_bytes()).hexdigest()
    with (PLANS / (JOB + ".json")).open("x") as writer:
        json.dump(plan, writer, indent=2)
        writer.write("\n")


if __name__ == "__main__":
    register()


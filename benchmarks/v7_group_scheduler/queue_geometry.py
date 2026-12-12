"""One-shot local dispatcher for the geometry rematch after the active source lock releases."""
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
JOB = "sketch5-v7-geometry-preview-200-2026-11-23-v1"
PLAN = Path("benchmarks/plans") / (JOB + ".json")
QUEUE = ROOT / "results" / "local-dispatch" / JOB
REMOTE_PYTHON = ".build/misty-system-allocator-v1/venv/bin/python"


def save(status, **details):
    state = dict(id=JOB, status=status, pid=os.getpid(), checkedAt=datetime.now(timezone.utc).isoformat(), **details)
    temp = QUEUE / "state.tmp"
    temp.write_text(json.dumps(state, indent=2) + "\n")
    temp.replace(QUEUE / "state.json")


def remote(*args, timeout=120):
    return subprocess.run([sys.executable, "scripts/remote_compute.py", *args], cwd=ROOT, text=True,
                          stdout=subprocess.PIPE, check=True, timeout=timeout).stdout


def dispatch():
    plan_bytes = (ROOT / PLAN).read_bytes()
    plan = json.loads(plan_bytes)
    assert plan["id"] == JOB
    (QUEUE / "registered-plan.json").write_bytes(plan_bytes)
    while True:
        status = json.loads(remote("status"))
        prior = next((row for row in status["jobs"] if row["id"] == JOB), None)
        if prior:
            save("already registered on Sketch5", remoteStatus=prior["status"])
            return
        active = [row["id"] for row in status["jobs"] if row.get("processPresent") or row["status"] in ("queued", "running")]
        if not active:
            break
        save("queued locally for Sketch5", waitingFor=active)
        time.sleep(45)
    assert (ROOT / PLAN).read_bytes() == plan_bytes
    save("uploading pinned inputs", planSha256=hashlib.sha256(plan_bytes).hexdigest())
    (QUEUE / "upload.log").write_text(remote("upload", "--upload-plan", str(PLAN), timeout=600))
    save("requesting detached Sketch5 job")
    launch = remote("run", "--id", JOB, "--managed-lock", "--", REMOTE_PYTHON, "-Bu",
                    "benchmarks/misty_thp/launch.py", "--mode", "off", "--", REMOTE_PYTHON,
                    "-Bu", plan["runner"], str(PLAN))
    save("dispatched to Sketch5", receipt=json.loads(launch))


if __name__ == "__main__":
    QUEUE.mkdir(parents=True, exist_ok=False)
    try:
        dispatch()
    except Exception as exc:
        save("stopped; inspect before any further dispatch", error=repr(exc))
        raise

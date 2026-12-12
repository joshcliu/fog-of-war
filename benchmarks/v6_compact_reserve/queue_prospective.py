"""Dispatch the independent recovery test after its source games and earlier jobs close."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.submission_composition.study import read, sha
from benchmarks.v6_misty_transfers.dispatch import remote, PYTHON
from benchmarks.v6_compact_reserve import queue_sibling_outcomes as prior

JOB = "sketch5-v6-dual-anchor-prospective-2026-11-20-v1"
PLAN = ROOT/"benchmarks/plans/sketch5-v6-dual-anchor-execution-2026-11-20-v1.json"
LEDGER = ROOT/"results/v6-dual-anchor-dispatch-2026-11-20-v1"


def state(status, **details):
    temporary = LEDGER/"state.tmp"
    temporary.write_text(json.dumps(dict(status=status, job=JOB, pid=os.getpid(),
        checkedAt=datetime.now(timezone.utc).isoformat(), **details),indent=2)+"\n")
    temporary.replace(LEDGER/"state.json")


def dispatch(pin):
    if sha(PLAN) != pin:
        raise ValueError("Changed execution manifest")
    plan = read(PLAN)
    assert read(ROOT/plan["macResult"])["qualifiesFreshReplication"]
    while True:
        jobs = {j["id"]:j for j in json.loads(remote("status"))["jobs"]}
        if JOB in jobs:
            raise ValueError("Job already registered on Sketch5")
        predecessor = jobs.get(prior.JOB, {})
        if predecessor.get("status") == "failed" or read(prior.LEDGER/"state.json")["status"] == "dispatch stopped":
            raise RuntimeError("Predecessor requires review")
        active = [key for key,j in jobs.items() if j.get("processPresent") or j.get("status") in ("running","queued")]
        if predecessor.get("status") == "completed" and not active:
            break
        state("waiting for earlier studies", active=active, predecessor=prior.JOB, protocolSha256=pin)
        time.sleep(55)
    state("uploading registered sources", protocolSha256=pin)
    (LEDGER/"upload.log").write_text(remote("upload","--upload-plan",str(PLAN),timeout=1200))
    command = ["run","--id",JOB,"--managed-lock","--",PYTHON,"-Bu","benchmarks/misty_thp/launch.py",
               "--mode","off","--",PYTHON,"-Bu","-m","benchmarks.v6_compact_reserve.prospective_dual",
               str(PLAN.relative_to(ROOT))]
    (LEDGER/"launch.log").write_text(remote(*command))
    state("dispatched on Sketch5", protocolSha256=pin)


if __name__ == "__main__":
    if len(sys.argv) == 2:
        try:
            dispatch(sys.argv[1])
        except BaseException as exc:
            state("dispatch stopped", error=repr(exc))
            raise
    else:
        plan = read(PLAN)
        assert read(ROOT/plan["macResult"])["qualifiesFreshReplication"]
        LEDGER.mkdir(exist_ok=False)
        pin = sha(PLAN)
        state("registered", protocolSha256=pin)
        with (LEDGER/"dispatcher.log").open("x") as log:
            proc = subprocess.Popen([sys.executable,"-Bu",__file__,pin], cwd=ROOT, stdin=subprocess.DEVNULL,
                                    stdout=log,stderr=log,start_new_session=True)
        print("Registered prospective dual-anchor study",proc.pid)

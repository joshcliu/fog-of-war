"""Dispatch the pinned study exactly once after the current source owner releases it."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from datetime import datetime, timezone

ROOT=Path(__file__).resolve().parents[2]
HERE=Path(__file__).resolve()
PLAN=ROOT/"benchmarks/plans/sketch5-v6-misty-transfers-2026-11-20-v1.json"
LEDGER=ROOT/"results/v6-misty-transfers-dispatch-2026-11-20-v1"
PREVIOUS="sketch5-v6-forced-pairs-2026-11-20-v1"
PYTHON=".build/misty-system-allocator-v1/venv/bin/python"


def save(state):
    state["checkedAt"]=datetime.now(timezone.utc).isoformat()
    file=LEDGER/"state.new";file.write_text(json.dumps(state,indent=2)+"\n");file.replace(LEDGER/"state.json")


def remote(*args,timeout=300):
    r=subprocess.run([sys.executable,"scripts/remote_compute.py",*args],cwd=ROOT,text=True,capture_output=True,timeout=timeout)
    if r.returncode:raise RuntimeError(r.stderr[-1600:]+r.stdout[-300:])
    return r.stdout


def worker():
    state=json.loads((LEDGER/"state.json").read_text())
    try:
        assert hashlib.sha256(PLAN.read_bytes()).hexdigest()==state["planSha256"]
        while True:
            rows=json.loads(remote("status"))["jobs"]
            assert not any(j["id"]==state["job"] for j in rows),"target job already exists"
            prior=next(j for j in rows if j["id"]==PREVIOUS)
            if prior["status"] not in ("running","queued","completed","failed"):raise ValueError(prior["status"])
            if prior["status"]=="failed":raise RuntimeError("predecessor failed; review infrastructure")
            live=[j["id"] for j in rows if j.get("processPresent") or j["status"] in ("running","queued")]
            if prior["status"]=="completed" and not live:break
            if prior["status"]=="running" and not prior.get("processPresent"):raise RuntimeError("predecessor process missing")
            state.update(status="waiting for active Sketch5 study",waitingFor=live,pid=os.getpid());save(state)
            time.sleep(45)
        state.update(status="uploading fixed inputs",waitingFor=[]);save(state)
        transfer=remote("upload","--upload-plan",str(PLAN),timeout=1200)
        (LEDGER/"transfer.log").write_text(transfer)
        launch=remote("run","--id",state["job"],"--managed-lock","--",PYTHON,"-Bu","benchmarks/misty_thp/launch.py",
                      "--mode","off","--",PYTHON,"-Bu","benchmarks/v6_misty_transfers/study.py",str(PLAN.relative_to(ROOT)))
        (LEDGER/"launch.log").write_text(launch)
        state.update(status="dispatched on Sketch5");save(state)
    except BaseException as e:
        state.update(status="dispatch stopped",error=repr(e));save(state);raise


if __name__=="__main__":
    if sys.argv[1:]==["--worker"]:worker()
    elif not sys.argv[1:]:
        LEDGER.mkdir(exist_ok=False)
        data=json.loads(PLAN.read_text())
        state=dict(status="registered",job=data["id"],predecessor=PREVIOUS,planSha256=hashlib.sha256(PLAN.read_bytes()).hexdigest())
        save(state)
        with (LEDGER/"dispatcher.log").open("x") as log:
            child=subprocess.Popen([sys.executable,"-Bu",HERE,"--worker"],cwd=ROOT,stdin=subprocess.DEVNULL,stdout=log,stderr=log,start_new_session=True)
        print("One-shot dispatcher",child.pid)
    else:raise SystemExit("unexpected arguments")

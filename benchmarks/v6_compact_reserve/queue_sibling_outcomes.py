"""Hand the registered outcome forks to Sketch5 after the local checks and earlier jobs."""
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.v6_compact_reserve import queue_full_games as prior
from benchmarks.v6_misty_transfers.dispatch import remote, PYTHON

JOB="sketch5-v6-sibling-outcomes-2026-11-20-v1"
PLAN=ROOT/"benchmarks/plans"/(JOB+".json")
LEDGER=ROOT/"results/v6-sibling-outcomes-dispatch-2026-11-20-v1"
QUALIFY=ROOT/"results/local-v6-sibling-outcomes-2026-11-20-v1"


def save(status, **fields):
    tmp=LEDGER/"state.tmp"
    tmp.write_text(json.dumps(dict(job=JOB,status=status,pid=os.getpid(),
        checkedAt=datetime.now(timezone.utc).isoformat(),**fields),indent=2)+"\n")
    tmp.replace(LEDGER/"state.json")


def dispatch(pin):
    if hashlib.sha256(PLAN.read_bytes()).hexdigest()!=pin:raise ValueError("Protocol changed")
    local=json.loads((QUALIFY/"summary.json").read_text())
    assert json.loads((QUALIFY/"contract.json").read_text())["passed"]
    if local["pairs"]!=2 or local["forfeits"]:
        save("local qualification failed",evidence=local)
        return
    while True:
        jobs={r["id"]:r for r in json.loads(remote("status"))["jobs"]}
        if JOB in jobs:raise RuntimeError("Already dispatched")
        previous=jobs.get(prior.JOB,{})
        parent=json.loads((prior.LEDGER/"state.json").read_text())
        if previous.get("status")=="failed" or parent["status"]=="dispatch stopped":raise RuntimeError("Predecessor requires review")
        live=[k for k,j in jobs.items() if j.get("processPresent") or j.get("status") in ("queued","running")]
        if not live and previous.get("status")=="completed":break
        save("waiting for earlier studies",active=live,predecessor=prior.JOB,protocolSha256=pin)
        time.sleep(55)
    save("uploading qualified experiment",protocolSha256=pin)
    (LEDGER/"upload.log").write_text(remote("upload","--upload-plan",str(PLAN),timeout=1200))
    cmd=["run","--id",JOB,"--managed-lock","--",PYTHON,"-Bu","benchmarks/misty_thp/launch.py","--mode","off",
         "--",PYTHON,"-Bu","benchmarks/v6_compact_reserve/outcome_forks.py",str(PLAN.relative_to(ROOT))]
    (LEDGER/"launch.log").write_text(remote(*cmd))
    save("dispatched on Sketch5",protocolSha256=pin)


if __name__=="__main__":
    if len(sys.argv)==2:
        try:dispatch(sys.argv[1])
        except BaseException as exc:
            save("dispatch stopped",error=repr(exc))
            raise
    else:
        LEDGER.mkdir(exist_ok=False)
        pin=hashlib.sha256(PLAN.read_bytes()).hexdigest()
        save("registered",protocolSha256=pin)
        with (LEDGER/"dispatcher.log").open("x") as log:
            proc=subprocess.Popen([sys.executable,"-Bu",__file__,pin],cwd=ROOT,stdin=subprocess.DEVNULL,
                                  stdout=log,stderr=log,start_new_session=True)
        print("Registered sibling-recovery outcome forks",proc.pid)

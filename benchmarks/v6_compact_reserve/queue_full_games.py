"""Hand the packed-reserve screen to Sketch5 once earlier registered jobs finish."""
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
from benchmarks.v6_misty_transfers.dispatch import remote,PYTHON

JOB="sketch5-v6-packed-reserve-games-2026-11-20-v1"
PLAN=ROOT/"benchmarks/plans"/(JOB+".json")
LEDGER=ROOT/"results/v6-packed-reserve-games-dispatch-2026-11-20-v1"
PREVIOUS="sketch5-v6-survival-replication-2026-11-20-v1"
PRIOR_LEDGER=ROOT/"results/v6-survival-replication-dispatch-2026-11-20-v1/state.json"


def state(status,**fields):
    tmp=LEDGER/"state.tmp"
    tmp.write_text(json.dumps(dict(job=JOB,pid=os.getpid(),status=status,
                checkedAt=datetime.now(timezone.utc).isoformat(),**fields),indent=2)+"\n")
    tmp.replace(LEDGER/"state.json")


def worker(pin):
    if hashlib.sha256(PLAN.read_bytes()).hexdigest()!=pin:
        raise ValueError("Changed full-game protocol")
    plan=json.loads(PLAN.read_text())
    assert json.loads((ROOT/plan["diagnostic"]/"summary.json").read_text())["gate"]
    while True:
        jobs={r["id"]:r for r in json.loads(remote("status"))["jobs"]}
        if JOB in jobs:
            raise ValueError("Already dispatched")
        previous=jobs.get(PREVIOUS,{})
        live=[n for n,j in jobs.items() if j.get("processPresent") or j["status"] in ("queued","running")]
        if previous.get("status")=="completed" and not live:
            break
        parent_state=json.loads(PRIOR_LEDGER.read_text())
        if previous.get("status")=="failed" or parent_state["status"]=="dispatch stopped":
            raise RuntimeError("Earlier job requires review")
        state("waiting for prior studies",active=live,predecessor=PREVIOUS,protocolSha256=pin)
        time.sleep(55)
    state("uploading pinned experiment",protocolSha256=pin)
    (LEDGER/"transfer.log").write_text(remote("upload","--upload-plan",str(PLAN),timeout=1200))
    cmd=["run","--id",JOB,"--managed-lock","--",PYTHON,"-Bu","benchmarks/misty_thp/launch.py",
         "--mode","off","--",PYTHON,"-Bu","benchmarks/v6_compact_reserve/full_games.py",str(PLAN.relative_to(ROOT))]
    (LEDGER/"launch.log").write_text(remote(*cmd))
    state("dispatched on Sketch5",protocolSha256=pin)


if __name__=="__main__":
    if len(sys.argv)==2:
        try:
            worker(sys.argv[1])
        except BaseException as exc:
            state("dispatch stopped",error=repr(exc))
            raise
    else:
        LEDGER.mkdir(exist_ok=False)
        pin=hashlib.sha256(PLAN.read_bytes()).hexdigest()
        state("registered",protocolSha256=pin)
        with (LEDGER/"dispatcher.log").open("x") as log:
            proc=subprocess.Popen([sys.executable,"-Bu",__file__,pin],cwd=ROOT,stdin=subprocess.DEVNULL,
                                 stdout=log,stderr=log,start_new_session=True)
        print("Registered packed-reserve experiments",proc.pid)

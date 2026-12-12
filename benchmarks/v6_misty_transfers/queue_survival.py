"""Queue the surprising survival-filter ablation behind the existing allocator and recovery studies."""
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
from benchmarks.v6_compact_reserve import dispatch as cold
from benchmarks.v6_search_allocation import dispatch as first, dispatch_signal as repeated
from benchmarks.v6_misty_transfers.dispatch import remote, PYTHON

JOB="sketch5-v6-survival-replication-2026-11-20-v1"
PLAN=ROOT/"benchmarks/plans"/(JOB+".json")
LEDGER=ROOT/"results/v6-survival-replication-dispatch-2026-11-20-v1"


def save(status, **details):
    file=LEDGER/"state.tmp"
    file.write_text(json.dumps(dict(job=JOB,status=status,**details,
                         checkedAt=datetime.now(timezone.utc).isoformat()),indent=2)+"\n")
    file.replace(LEDGER/"state.json")


def worker(pin):
    if hashlib.sha256(PLAN.read_bytes()).hexdigest()!=pin:
        raise ValueError("Protocol changed")
    plan=json.loads(PLAN.read_text())
    while True:
        jobs={r["id"]:r for r in json.loads(remote("status"))["jobs"]}
        if JOB in jobs:
            raise RuntimeError("Replication already has a remote receipt")
        active=[name for name,r in jobs.items() if r.get("processPresent") or r["status"] in ("queued","running")]
        ready=True
        for module in (first,cold,repeated):
            job=jobs.get(module.STUDY,{})
            state=json.loads((module.LEDGER/"state.json").read_text())["status"]
            if job.get("status")=="failed" or state=="dispatch stopped":
                raise RuntimeError(module.STUDY+" needs review")
            if job.get("status")=="running" and not job.get("processPresent"):
                raise RuntimeError(module.STUDY+" has no live process")
            if job.get("status")!="completed" and not (module is repeated and state=="stopped at feasibility gate"):
                ready=False
        if ready and not active:
            break
        save("waiting for earlier studies",active=active,protocolSha256=pin,pid=os.getpid())
        time.sleep(60)
    summary=json.loads((ROOT/plan["frozenParent"]/"summary.json").read_text())
    cell=summary["panels"]["reserve/relaxed"]
    if cell["closed"]!=24 or cell["forfeits"] or 24-cell["points"]<15:
        save("discovery condition failed",cell=cell)
        return
    save("uploading pinned experiment",protocolSha256=pin)
    (LEDGER/"transfer.log").write_text(remote("upload","--upload-plan",str(PLAN),timeout=1200))
    cmd=["run","--id",JOB,"--managed-lock","--",PYTHON,"-Bu","benchmarks/misty_thp/launch.py","--mode","off",
         "--",PYTHON,"-Bu","benchmarks/v6_misty_transfers/survival_replication.py",str(PLAN.relative_to(ROOT))]
    (LEDGER/"launch.log").write_text(remote(*cmd))
    save("dispatched on Sketch5",protocolSha256=pin)


if __name__=="__main__":
    if len(sys.argv)==2:
        try:
            worker(sys.argv[1])
        except BaseException as exc:
            save("dispatch stopped",error=repr(exc))
            raise
    else:
        LEDGER.mkdir(exist_ok=False)
        pin=hashlib.sha256(PLAN.read_bytes()).hexdigest()
        save("registered",protocolSha256=pin)
        with (LEDGER/"dispatcher.log").open("x") as log:
            child=subprocess.Popen([sys.executable,"-Bu",__file__,pin],cwd=ROOT,stdin=subprocess.DEVNULL,
                                   stdout=log,stderr=log,start_new_session=True)
        print("Registered one-shot study",child.pid)

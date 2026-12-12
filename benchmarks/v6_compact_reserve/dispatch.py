"""Dispatch the reviewed cold-reserve study behind the already registered research queue."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time
from datetime import datetime,timezone

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.v6_misty_transfers.dispatch import remote,PYTHON
from benchmarks.v6_search_allocation.dispatch import LEDGER as allocator_ledger, STUDY as allocator_job

STUDY="sketch5-v6-cold-recovery-2026-11-20-v1"
PLAN=ROOT/"benchmarks/plans"/(STUDY+".json")
LEDGER=ROOT/"results/v6-cold-recovery-dispatch-2026-11-20-v1"
STORAGE=ROOT/"results/local-v6-cold-reserve-2026-11-20-v1"
CONTRACT=ROOT/"results/local-v6-cold-player-contract-2026-11-20-v1"


def state(status,**fields):
    data=dict(job=STUDY,status=status,checkedAt=datetime.now(timezone.utc).isoformat(),**fields)
    tmp=LEDGER/"state.tmp";tmp.write_text(json.dumps(data,indent=2)+"\n");tmp.replace(LEDGER/"state.json")


def worker(digest):
    if hashlib.sha256(PLAN.read_bytes()).hexdigest()!=digest:raise ValueError("Modified protocol")
    for directory,file,key in [(STORAGE,"summary.json","packedGate"),(CONTRACT,"contract.json","ok")]:
        if (directory/"failure.json").exists() or not json.loads((directory/file).read_text())[key]:
            raise RuntimeError(f"Missing local qualification {directory.name}")
    while True:
        jobs={j["id"]:j for j in json.loads(remote("status"))["jobs"]}
        if STUDY in jobs:raise ValueError("Target already exists")
        active=[j["id"] for j in jobs.values() if j.get("processPresent") or j["status"] in ("queued","running")]
        previous=jobs.get(allocator_job)
        if previous and previous["status"]=="completed" and not active:break
        if previous and (previous["status"]=="failed" or previous["status"]=="running" and not previous.get("processPresent")):
            raise RuntimeError("Predecessor needs review")
        if not previous and json.loads((allocator_ledger/"state.json").read_text())["status"]=="dispatch stopped":
            raise RuntimeError("Allocation study dispatcher needs review")
        state("waiting for previous studies",active=active,predecessor=allocator_job,protocolSha256=digest)
        time.sleep(60)
    state("uploading pinned inputs",protocolSha256=digest)
    (LEDGER/"transfer.log").write_text(remote("upload","--upload-plan",str(PLAN),timeout=1200))
    receipt=remote("run","--id",STUDY,"--managed-lock","--",PYTHON,"-Bu","benchmarks/misty_thp/launch.py",
        "--mode","off","--",PYTHON,"-Bu","benchmarks/v6_compact_reserve/recovery_study.py",str(PLAN.relative_to(ROOT)))
    (LEDGER/"launch.log").write_text(receipt)
    state("dispatched on Sketch5",protocolSha256=digest)


if __name__=="__main__":
    if len(sys.argv)==1:
        LEDGER.mkdir(exist_ok=False)
        digest=hashlib.sha256(PLAN.read_bytes()).hexdigest();state("registered",protocolSha256=digest)
        with (LEDGER/"dispatcher.log").open("x") as log:
            p=subprocess.Popen([sys.executable,"-Bu",__file__,digest],cwd=ROOT,start_new_session=True,
                stdin=subprocess.DEVNULL,stdout=log,stderr=log)
        print("One-shot dispatcher",p.pid)
    else:
        try:worker(sys.argv[1])
        except BaseException as e:
            state("dispatch stopped",error=repr(e))
            raise

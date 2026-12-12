"""Wait for both preceding owners and the local qualification, then dispatch once."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.v6_misty_transfers import dispatch as transfers
from benchmarks.paper_clock.study import save

STUDY="sketch5-v6-allocation-game-forks-2026-11-20-v1"
PLAN=ROOT/"benchmarks/plans"/(STUDY+".json")
LEDGER=ROOT/"results/v6-allocation-game-forks-dispatch-2026-11-20-v1"
PRIOR=("sketch5-v6-forced-pairs-2026-11-20-v1", "sketch5-v6-misty-transfers-2026-11-20-v1")


def save_state(state,status,**update):
    from datetime import datetime,timezone
    state.update(status=status,checkedAt=datetime.now(timezone.utc).isoformat(),**update)
    save(LEDGER/"state.json",state)


def dispatch(state):
    if hashlib.sha256(PLAN.read_bytes()).hexdigest()!=state["sha256"]:
        raise ValueError("Protocol changed")
    local=ROOT/json.loads(PLAN.read_text())["localQualification"]
    while not (local/"summary.json").exists():
        if (local/"failure.json").exists():
            raise RuntimeError("Local game qualification failed")
        save_state(state,"waiting for local terminal qualification")
        time.sleep(30)
    checks=json.loads((local/"summary.json").read_text())
    if checks["enrolled"]!=1 or checks["forfeits"] or len(checks["points"])!=3:
        raise ValueError("Incomplete local terminal qualification")
    while True:
        rows={j["id"]:j for j in json.loads(transfers.remote("status"))["jobs"]}
        if STUDY in rows:raise RuntimeError("Target job already exists")
        live=[j["id"] for j in rows.values() if j.get("processPresent") or j["status"] in ("queued","running")]
        for prior in PRIOR:
            if prior in rows:
                job=rows[prior]
                if job["status"]=="failed" or (job["status"]=="running" and not job.get("processPresent")):
                    raise RuntimeError(f"Predecessor needs review: {prior}")
        transfer_state=json.loads((transfers.LEDGER/"state.json").read_text())
        if PRIOR[-1] not in rows and transfer_state["status"]=="dispatch stopped":
            raise RuntimeError("Transfer dispatcher stopped; preserve its position in queue")
        if not live and all(rows.get(prior,{}).get("status")=="completed" for prior in PRIOR):break
        save_state(state,"waiting for predecessors",waitingFor=live or list(PRIOR))
        time.sleep(60)
    save_state(state,"uploading pinned sources",waitingFor=[])
    (LEDGER/"transfer.log").write_text(transfers.remote("upload","--upload-plan",str(PLAN),timeout=1200))
    py=transfers.PYTHON
    receipt=transfers.remote("run","--id",STUDY,"--managed-lock","--",py,"-Bu","benchmarks/misty_thp/launch.py",
            "--mode","off","--",py,"-Bu","benchmarks/v6_search_allocation/linux_study.py",str(PLAN.relative_to(ROOT)))
    (LEDGER/"launch.log").write_text(receipt)
    save_state(state,"dispatched on Sketch5")


if __name__=="__main__":
    if sys.argv[1:]==["--worker"]:
        state=json.loads((LEDGER/"state.json").read_text())
        try:dispatch(state)
        except BaseException as err:
            save_state(state,"dispatch stopped",error=repr(err))
            raise
    elif len(sys.argv)==1:
        LEDGER.mkdir(exist_ok=False)
        state=dict(job=STUDY,predecessors=PRIOR,sha256=hashlib.sha256(PLAN.read_bytes()).hexdigest())
        save_state(state,"registered")
        with (LEDGER/"dispatcher.log").open("x") as log:
            process=subprocess.Popen([sys.executable,"-Bu",__file__,"--worker"],cwd=ROOT,start_new_session=True,
                                    stdin=subprocess.DEVNULL,stdout=log,stderr=log)
        print("Registered one-shot dispatcher",process.pid)
    else:raise SystemExit("unexpected arguments")

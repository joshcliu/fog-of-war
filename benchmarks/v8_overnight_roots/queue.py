"""Hand three already sealed protocols to the Sketch5 queue in one upload window."""
import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.v6_misty_transfers.dispatch import PYTHON, remote
from benchmarks.v8_overnight_roots.register import ID, AFTER, WIDTH

ORDER=(WIDTH,AFTER,ID)
PRIOR="sketch5-v8-black-weight-replication-2026-11-25-v1"
LEDGER=ROOT/"results/local-dispatch"/ID
PLANS={job:Path("benchmarks/plans")/(job+".json") for job in ORDER}


def status():
    return {r["id"]:r for r in json.loads(remote("status"))["jobs"]}


def persist(state):
    state["checkedAt"]=datetime.now(timezone.utc).isoformat()
    file=LEDGER/"state.tmp"
    file.write_text(json.dumps(state,indent=2)+"\n")
    file.replace(LEDGER/"state.json")


def handoff():
    state=json.loads((LEDGER/"state.json").read_bytes())
    try:
        state["pid"]=os.getpid()
        staged=False
        while True:
            for job,path in PLANS.items():
                if hashlib.sha256((ROOT/path).read_bytes()).hexdigest()!=state["plans"][job]:
                    raise ValueError("Sealed plan changed: "+job)
            jobs=status()
            active=[j for j,r in jobs.items() if r.get("processPresent") or r["status"] in ("queued","running")]
            registered={j:jobs[j]["status"] for j in ORDER if j in jobs}
            state.update(active=active,registered=registered)
            if any("interrupted" in s or "unverified" in s or s=="failed" for s in registered.values()):
                raise RuntimeError("A registered study requires review: "+str(registered))
            if len(registered)==len(ORDER):
                state.update(status="all studies registered on Sketch5")
                persist(state)
                return
            if not staged:
                if PRIOR not in jobs or jobs[PRIOR]["status"] not in ("completed","running"):
                    raise RuntimeError("Review preceding worker before upload")
                if active:
                    state.update(status="queued locally for next free Sketch5 source lock")
                    persist(state)
                    time.sleep(9)
                    continue
                state.update(status="uploading pinned union under source lock")
                persist(state)
                args=["upload"]
                for j in ORDER:
                    args.extend(("--upload-plan",str(PLANS[j])))
                try:
                    transfer=remote(*args,timeout=1200)
                except RuntimeError as e:
                    if ("BlockingIOError" in str(e) or "Resource temporarily unavailable" in str(e)
                            or any(r["status"] in ("queued","running") for r in status().values())):
                        time.sleep(9)
                        continue
                    raise
                (LEDGER/"transfer.log").write_text(transfer)
                staged=True
                continue
            # All files have been verified on the server. Its existing source
            # and compute locks serialize these unmodified study commands.
            job=next(j for j in ORDER if j not in registered)
            plan=json.loads((ROOT/PLANS[job]).read_bytes())
            state.update(status="registering "+job)
            persist(state)
            try:
                receipt=json.loads(remote("run","--id",job,"--managed-lock","--",PYTHON,"-Bu",
                    "benchmarks/misty_thp/launch.py","--mode","off","--",PYTHON,"-Bu",plan["runner"],str(PLANS[job])))
                assert receipt["id"]==job
                (LEDGER/(job+"-launch.json")).write_text(json.dumps(receipt)+"\n")
            except RuntimeError as e:
                # The existing per-job waiter might have registered this same ID.
                if "FileExistsError" not in str(e) or job not in status():
                    raise
            time.sleep(2)
    except BaseException as e:
        state.update(status="handoff stopped; inspect before resuming",error=str(e))
        persist(state)
        raise


if __name__=="__main__":
    if sys.argv[1:]==["--worker"]:
        handoff()
    elif not sys.argv[1:]:
        LEDGER.mkdir(exist_ok=False,parents=True)
        info={}
        for job,path in PLANS.items():
            raw=(ROOT/path).read_bytes()
            assert json.loads(raw)["id"]==job
            if job!=ID:
                assert (LEDGER.parent/job/"registered-plan.json").read_bytes()==raw
            else:
                (LEDGER/"registered-plan.json").write_bytes(raw)
            info[job]=hashlib.sha256(raw).hexdigest()
        persist(dict(id=ID,status="starting local handoff",plans=info))
        with (LEDGER/"dispatch.log").open("x") as log:
            child=subprocess.Popen([sys.executable,"-Bu",__file__,"--worker"],cwd=ROOT,stdin=subprocess.DEVNULL,
                                   stdout=log,stderr=log,start_new_session=True)
            if sys.platform=="darwin":
                subprocess.Popen(["/usr/bin/caffeinate","-i","-w",str(child.pid)],stdin=subprocess.DEVNULL,
                                 stdout=log,stderr=log,start_new_session=True)
        print("Overnight handoff PID",child.pid)
    else:
        raise SystemExit("Unexpected arguments")

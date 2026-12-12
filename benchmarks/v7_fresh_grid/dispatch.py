"""Hand the sealed grid to the existing Sketch5 worker when earlier jobs release it."""
import argparse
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
from benchmarks.v6_misty_transfers.dispatch import remote, PYTHON

JOB="sketch5-v7-fresh-root-grid-2026-11-23-v1"
PREVIOUS="sketch5-v7-geometry-preview-200-2026-11-23-v1"
QUEUE=ROOT/"results/local-dispatch"/JOB
PLAN=Path("benchmarks/plans")/(JOB+".json")
RESOURCE_PLAN=None


def save(status, **kw):
    path=QUEUE/"state.tmp"
    path.write_text(json.dumps(dict(id=JOB,status=status,pid=os.getpid(),
                    checkedAt=datetime.now(timezone.utc).isoformat(),
                    **({"resourcePlan":str(RESOURCE_PLAN)} if RESOURCE_PLAN else {}),**kw),indent=2)+"\n")
    path.replace(QUEUE/"state.json")


def dispatch():
    sealed=(QUEUE/"registered-plan.json").read_bytes()
    resources = (QUEUE/"registered-resources.json").read_bytes() if RESOURCE_PLAN else None
    while True:
        if RESOURCE_PLAN and (ROOT/RESOURCE_PLAN).read_bytes()!=resources:
            raise ValueError("Resource amendment changed since it was queued")
        if (ROOT/PLAN).read_bytes()!=sealed:
            raise ValueError("Protocol changed since it was queued")
        jobs={r["id"]:r for r in json.loads(remote("status"))["jobs"]}
        if JOB in jobs:
            save("already registered on Sketch5",remoteStatus=jobs[JOB]["status"])
            return
        active=[j["id"] for j in jobs.values() if j.get("processPresent") or j["status"] in ("queued","running")]
        if PREVIOUS in jobs and not active:
            break
        save("queued locally for Sketch5",active=active,predecessor=PREVIOUS)
        time.sleep(45)
    save("uploading pinned inputs",planSha256=hashlib.sha256(sealed).hexdigest())
    transfer_args = ["--upload-plan",str(PLAN)]
    wrapper_args = []
    if resources:
        resource = json.loads(resources)
        wrapper = resource["wrapper"]
        if hashlib.sha256((ROOT/wrapper).read_bytes()).hexdigest()!=resource["hashes"][wrapper]:
            raise ValueError("Resource wrapper changed since registration")
        transfer_args.extend(["--upload-plan",str(RESOURCE_PLAN)])
        wrapper_args = [wrapper,str(RESOURCE_PLAN)]
    (QUEUE/"transfer.log").write_text(remote("upload",*transfer_args,timeout=1200))
    plan=json.loads(sealed)
    receipt=remote("run","--id",JOB,"--managed-lock","--",PYTHON,"-Bu","benchmarks/misty_thp/launch.py",
                   "--mode","off","--",PYTHON,"-Bu",*wrapper_args,plan["runner"],str(PLAN))
    save("dispatched on Sketch5",receipt=json.loads(receipt))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--job", default=JOB, help="ID of a sealed plan in benchmarks/plans")
    parser.add_argument("--after", default=PREVIOUS, help="Preceding Sketch5 job ID")
    parser.add_argument("--resource-plan",type=Path,help="Optional sealed Sketch5 CPU partition amendment")
    parser.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    args=parser.parse_args()
    if not all(name.startswith("sketch5-") and all(c.isalnum() or c in "-_" for c in name)
               for name in (args.job,args.after)) or args.job==args.after:
        parser.error("Expected two distinct Sketch5 job IDs")
    JOB,PREVIOUS=args.job,args.after
    QUEUE=ROOT/"results/local-dispatch"/JOB
    PLAN=Path("benchmarks/plans")/(JOB+".json")
    RESOURCE_PLAN=args.resource_plan
    if RESOURCE_PLAN and (RESOURCE_PLAN.parent!=Path("benchmarks/plans") or RESOURCE_PLAN.suffix!=".json"):
        parser.error("Expected a resource plan in benchmarks/plans")
    if json.loads((ROOT/PLAN).read_bytes())["id"]!=JOB:
        parser.error("Plan ID differs from the requested job")
    if args.worker:
        try:
            dispatch()
        except Exception as exc:
            save("stopped; inspect before dispatch",error=str(exc))
            raise
    else:
        QUEUE.mkdir(parents=True,exist_ok=False)
        (QUEUE/"registered-plan.json").write_bytes((ROOT/PLAN).read_bytes())
        if RESOURCE_PLAN:
            (QUEUE/"registered-resources.json").write_bytes((ROOT/RESOURCE_PLAN).read_bytes())
        save("starting dispatcher")
        with (QUEUE/"dispatch.log").open("x") as log:
            worker=subprocess.Popen([sys.executable,"-Bu",__file__,"--job",JOB,"--after",PREVIOUS,*(["--resource-plan",str(RESOURCE_PLAN)] if RESOURCE_PLAN else []),"--worker"],cwd=ROOT,stdin=subprocess.DEVNULL,
                                    stdout=log,stderr=log,start_new_session=True)
        print("Dispatcher PID",worker.pid)

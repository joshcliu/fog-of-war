"""Launch the reply-expansion comparison after the existing Sketch5 studies."""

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
from benchmarks.v6_misty_transfers.dispatch import PYTHON, remote
from benchmarks.v6_compact_reserve import queue_prospective as prior

JOB = "sketch5-v6-twin-match-2026-11-20-v1"
PLAN = ROOT/"benchmarks/plans"/(JOB+".json")
LEDGER = ROOT/"results/v6-twin-match-dispatch-2026-11-20-v1"


def state(status, **fields):
    temp=LEDGER/"state.tmp"
    temp.write_text(json.dumps(dict(job=JOB, pid=os.getpid(), checkedAt=datetime.now(timezone.utc).isoformat(),
                                    status=status, **fields),indent=2)+"\n")
    temp.replace(LEDGER/"state.json")


def local_gate(plan):
    evidence = ROOT / plan["engineeringEvidence"]
    if any(sha(evidence / file) != digest for file, digest in plan["localEvidenceSha256"].items()):
        return False
    report = read(evidence / "summary.json")
    if report["games"]!=12 or any(p["forfeits"] for p in report["panels"].values()):
        return False
    active=set()
    for path in (ROOT/plan["engineeringEvidence"]).glob("*/*score.json"):
        game=read(path)
        for side,stats in game["work"].items():
            arm=game["arm"] if side==game["color"] else game["opponent"]
            if arm in ("blind","same") and stats["activeTurns"]>0:
                active.add((arm,side))
    return len(active)==4


def dispatch(pin):
    if sha(PLAN)!=pin or not local_gate(read(PLAN)):
        raise RuntimeError("Protocol or local engineering gate failed")
    while True:
        jobs={j["id"]:j for j in json.loads(remote("status"))["jobs"]}
        if JOB in jobs:
            raise RuntimeError("Job already registered")
        predecessor=jobs.get(prior.JOB,{})
        if predecessor.get("status")=="failed" or read(prior.LEDGER/"state.json")["status"]=="dispatch stopped":
            raise RuntimeError("Preceding study needs review")
        active=[name for name,j in jobs.items() if j.get("processPresent") or j["status"] in ("queued","running")]
        if predecessor.get("status")=="completed" and not active:
            break
        state("waiting for earlier studies",active=active,predecessor=prior.JOB,protocolSha256=pin)
        time.sleep(55)
    state("uploading pinned sources",protocolSha256=pin)
    (LEDGER/"upload.log").write_text(remote("upload","--upload-plan",str(PLAN),timeout=1200))
    args=["run","--id",JOB,"--managed-lock","--",PYTHON,"-Bu","benchmarks/misty_thp/launch.py",
          "--mode","off","--",PYTHON,"-Bu","-m","benchmarks.v6_search_allocation.twin_match",str(PLAN.relative_to(ROOT))]
    (LEDGER/"launch.log").write_text(remote(*args))
    state("dispatched on Sketch5",protocolSha256=pin)


if __name__=="__main__":
    if len(sys.argv)==2:
        try:
            dispatch(sys.argv[1])
        except BaseException as exc:
            state("dispatch stopped",error=repr(exc))
            raise
    elif not sys.argv[1:]:
        if not local_gate(read(PLAN)):
            raise RuntimeError("Linux engineering gate closed")
        LEDGER.mkdir(exist_ok=False)
        pin=sha(PLAN)
        state("registered",protocolSha256=pin)
        with (LEDGER/"dispatcher.log").open("x") as log:
            child=subprocess.Popen([sys.executable,"-Bu",__file__,pin],cwd=ROOT,stdin=subprocess.DEVNULL,
                                   stdout=log,stderr=log,start_new_session=True)
        print("Queued reply-expansion matches",child.pid)
    else:
        raise ValueError("unexpected argument")

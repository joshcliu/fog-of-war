"""Submit both pinned jobs together after the running sighting study."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from benchmarks.v8_overnight_roots import queue
from benchmarks.v8_overnight_roots.amend import AFTER,WIDTH2,NIGHT2

WIDTH2=WIDTH2[:-1]+"3"
NIGHT2=NIGHT2[:-1]+"3"
queue.ORDER=(WIDTH2,NIGHT2)
queue.PRIOR=AFTER
queue.ID=NIGHT2
queue.PLANS={j:Path("benchmarks/plans")/(j+".json") for j in queue.ORDER}
queue.LEDGER=queue.ROOT/"results/local-dispatch"/NIGHT2


def submit():
    ledger=queue.LEDGER
    ledger.mkdir(parents=True,exist_ok=False)
    pins={}
    for j,path in queue.PLANS.items():
        raw=(queue.ROOT/path).read_bytes()
        assert json.loads(raw)["id"]==j
        pins[j]=hashlib.sha256(raw).hexdigest()
        (ledger/(j+".json")).write_bytes(raw)
    queue.persist(dict(id=NIGHT2,status="starting handoff",plans=pins))
    with (ledger/"dispatch.log").open("x") as log:
        proc=subprocess.Popen([sys.executable,"-Bu","-m","benchmarks.v8_overnight_roots.queue_followup","--worker"],
            cwd=queue.ROOT,start_new_session=True,stdin=subprocess.DEVNULL,stdout=log,stderr=log)
        if sys.platform=="darwin":
            subprocess.Popen(["/usr/bin/caffeinate","-i","-w",str(proc.pid)],stdin=subprocess.DEVNULL,
                             stdout=log,stderr=log,start_new_session=True)
    print("Dispatch PID",proc.pid)


if __name__=="__main__":
    if sys.argv[1:]==["--worker"]:
        queue.handoff()
    elif not sys.argv[1:]:
        submit()
    else:
        raise SystemExit("Unexpected arguments")

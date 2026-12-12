"""Register one gated repeated-stream study behind the three earlier Linux studies."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.v6_misty_transfers.dispatch import remote,PYTHON
from benchmarks.v6_compact_reserve import dispatch as cold
from benchmarks.v6_search_allocation import dispatch as feasibility

STUDY="sketch5-v6-allocation-repeat-signal-2026-11-20-v1"
PLAN=ROOT/"benchmarks/plans"/(STUDY+".json")
LEDGER=ROOT/"results/v6-allocation-repeat-dispatch-2026-11-20-v1"


def record(status,**props):
    data=dict(job=STUDY,status=status,checkedAt=datetime.now(timezone.utc).isoformat(),**props)
    tmp=LEDGER/"state.tmp";tmp.write_text(json.dumps(data,indent=2)+"\n");tmp.replace(LEDGER/"state.json")


def dispatch(protocol_hash):
    if hashlib.sha256(PLAN.read_bytes()).hexdigest()!=protocol_hash:raise ValueError("Protocol changed")
    spec=json.loads(PLAN.read_text())
    passed=False
    while True:
        jobs={r["id"]:r for r in json.loads(remote("status"))["jobs"]}
        if STUDY in jobs:raise RuntimeError("Existing repeated-stream job, inspect its receipt")
        active=[k for k,r in jobs.items() if r.get("processPresent") or r["status"] in ("queued","running")]
        for module in (feasibility,cold):
            j=jobs.get(module.STUDY)
            if j and (j["status"]=="failed" or j["status"]=="running" and not j.get("processPresent")):
                raise RuntimeError(module.STUDY+" needs review")
            if not j and json.loads((module.LEDGER/"state.json").read_text())["status"]=="dispatch stopped":
                raise RuntimeError(module.STUDY+" dispatcher stopped")
        if not passed and jobs.get(feasibility.STUDY,{}).get("status")=="completed":
            remote("fetch","--fetch-study",feasibility.STUDY,timeout=1200)
            prior=ROOT/spec["previousOutput"]
            if hashlib.sha256((prior/"protocol.json").read_bytes()).hexdigest()!=spec["previousProtocolSha256"]:
                raise ValueError("Feasibility protocol differs")
            mechanism=json.loads((prior/"mechanism.json").read_text())
            if not mechanism["passed"]:
                record("stopped at feasibility gate",eligible=mechanism["eligible"])
                return
            passed=True
        if passed and jobs.get(cold.STUDY,{}).get("status")=="completed" and not active:break
        record("waiting for previous studies",feasibilityPassed=passed,active=active,protocolSha256=protocol_hash)
        time.sleep(60)
    record("uploading pinned inputs",protocolSha256=protocol_hash)
    (LEDGER/"transfer.log").write_text(remote("upload","--upload-plan",str(PLAN),timeout=1200))
    receipt=remote("run","--id",STUDY,"--managed-lock","--",PYTHON,"-Bu","benchmarks/misty_thp/launch.py",
                   "--mode","off","--",PYTHON,"-Bu","benchmarks/v6_search_allocation/repeat_signal.py",str(PLAN.relative_to(ROOT)))
    (LEDGER/"launch.log").write_text(receipt)
    record("dispatched on Sketch5",protocolSha256=protocol_hash)


if __name__=="__main__":
    if len(sys.argv)==1:
        LEDGER.mkdir(exist_ok=False)
        digest=hashlib.sha256(PLAN.read_bytes()).hexdigest()
        record("registered",protocolSha256=digest)
        with (LEDGER/"dispatcher.log").open("x") as f:
            child=subprocess.Popen([sys.executable,"-Bu",__file__,digest],cwd=ROOT,stdin=subprocess.DEVNULL,
                                   stdout=f,stderr=f,start_new_session=True)
        print("Registered one-shot study",child.pid)
    else:
        try:dispatch(sys.argv[1])
        except BaseException as e:
            record("dispatch stopped",error=repr(e));raise

"""Play both fixed actions on matched continuations, using the audited private-actor runner."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import sys
import threading

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.correction_returns.study import execution, hardware, pins, read, replace, roster_pins, save, verify
from benchmarks.compute_slot import compute_slot
from benchmarks.correction_returns.shortlist_value import compare


def main(path):
    plan=read(path)
    assert len(plan["jobs"])==16*len(plan["cases"])
    out=ROOT / plan["output"]
    with compute_slot(plan["id"]) as fd:
        out.mkdir(exist_ok=False)
        save(out/"protocol.json",plan)
        hashes=pins(plan)
        hashes.update(roster_pins(plan))
        verify(hashes)
        save(out/"pins.json",hashes)
        hw=hardware(plan)
        save(out/"hardware.json", hw)
        execution.LANES=hw["lanes"]
        slots=out/"startup-slots"
        slots.mkdir()
        for i in range(2): (slots/str(i)).touch(exist_ok=False)
        from benchmarks.correction_returns.branch import qualify_resolve
        preflight=out/"parity"
        preflight.mkdir()
        affinity=os.sched_getaffinity(0)
        try:
            os.sched_setaffinity(0,hw["lanes"][0])
            qualify_resolve(plan,preflight,slots)
        finally:
            os.sched_setaffinity(0,affinity)
        lock=threading.Lock()
        jobs=iter(plan["jobs"])
        stop=threading.Event()
        rows=[]

        def lane(i):
            while True:
                with lock:
                    job=None if stop.is_set() else next(jobs,None)
                if job is None: return
                directory=out/f"branch-{job['index']:04d}"
                directory.mkdir(exist_ok=False)
                try:
                    command=[str(ROOT/plan["python"]), "-B", str(ROOT/"benchmarks/correction_returns/branch.py"),
                             str(path),str(job["index"])]
                    stats=execution.run_logged(command,directory/"execution",i,timeout=plan["branchWallSeconds"],slot_fd=fd)
                    if stats["returncode"]!=0: raise RuntimeError(f"branch exited {stats['returncode']}")
                    row=read(directory/"result.json")
                    for side in ("white", "black"):
                        if read(directory/side/"exit.json")["returncode"] != 0:
                            raise RuntimeError(f"{side} continuation actor exited abnormally")
                except Exception as exc:
                    stop.set()
                    row=dict(status="failed",error=repr(exc),job=job)
                    save(directory/"failure.json",row)
                with lock:
                    rows.append(row)
                    replace(out/"progress.json",dict(finished=len(rows),statuses=dict(Counter(r["status"] for r in rows))))

        with ThreadPoolExecutor(hw["workers"]) as pool:
            list(pool.map(lane,range(hw["workers"])))
        verify(hashes)
        rows.sort(key=lambda r:r["job"]["index"])
        save(out/"rows.json",rows)
        assert not stop.is_set() and len(rows)==len(plan["jobs"]), "Retain failed branch and siblings; stop for review"
        save(out/"comparison.json",compare(plan,rows))


if __name__ == "__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("--plan",type=Path,required=True)
    main(ap.parse_args().plan.resolve())

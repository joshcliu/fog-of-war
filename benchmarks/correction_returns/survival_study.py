"""Play both fixed actions on matched continuations, using the audited private-actor runner."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import random
import sys
import threading

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.correction_returns.study import execution, hardware, pins, read, replace, roster_pins, save, verify
from benchmarks.compute_slot import compute_slot


def compare_survival(plan, rows):
    assert len(rows)==len(plan["jobs"]) and all(r["status"] in ("complete","censored") for r in rows)
    table={}
    for r in rows:
        j=r["job"]
        assert j==plan["jobs"][j["index"]]
        key=j["parent"],j["opponent"],j["repeat"],j["action"]
        assert key not in table
        table[key]=r
    summary={}
    for opponent in ("release","misty-resolve"):
        by_family=defaultdict(list)
        totals=[[0.,0.],[0.,0.]]
        for c in plan["cases"].values():
            family=c["originOpponent"],c["originSeed"]
            for repeat in range(2):
                arms=[table[c["index"],opponent,repeat,a] for a in (0,1)]
                assert arms[0]["receipt"]==arms[1]["receipt"]
                bounds=[]
                for action,r in enumerate(arms):
                    y=r["result"]
                    assert y in ("*","1-0","0-1","1/2-1/2")
                    pts=.5 if y=="1/2-1/2" else float((y=="1-0")==(c["side"]=="white"))
                    lo,hi=(0.,1.) if y=="*" else (pts,pts)
                    totals[action][0]+=lo
                    totals[action][1]+=hi
                    bounds.append((lo,hi))
                by_family[family].append(bounds[1][0]-bounds[0][1])
        groups=list(by_family.values())
        assert len(groups)==44
        rng=random.Random(2112008101)
        draws=[]
        for _ in range(5000):
            sample=rng.choices(groups,k=len(groups))
            draws.append(sum(map(sum,sample))/sum(map(len,sample)))
        draws.sort()
        lower_gain=sum(map(sum,groups))
        interval=[draws[124],draws[4874]]
        summary[opponent]=dict(pairedComparisons=sum(map(len,groups)),originalPointBounds=totals[0],alternativePointBounds=totals[1],
                  conservativePointGain=lower_gain, pairedMeanGainInterval=interval,passed=lower_gain>0 and interval[0]>0)
    return dict(opponents=summary,passed=all(s["passed"] for s in summary.values()),terminalStatus=Counter(r["status"] for r in rows),
                completeGamesFromOpening=False)


def main(path):
    plan=read(path)
    assert len(plan["jobs"])==8*len(plan["cases"])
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
        save(out/"comparison.json",compare_survival(plan,rows))


if __name__ == "__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("--plan",type=Path,required=True)
    main(ap.parse_args().plan.resolve())

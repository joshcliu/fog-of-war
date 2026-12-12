"""Measure the two previously unplayed alternatives with the original actor seeds."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import argparse
import json
import os
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.correction_returns.study import hardware, execution, pins, roster_pins, verify
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha


def main(path):
    p=read(path)
    old=read(ROOT/p["baselinePlan"])
    out=ROOT/p["output"]
    with compute_slot(p["id"]) as fd:
        out.mkdir(exist_ok=False)
        save(out/"protocol.json",p)
        checks=pins(p)
        checks.update(roster_pins(p))
        verify(checks)
        save(out/"pins.json",checks)
        hw=hardware(p)
        save(out/"hardware.json",hw)
        execution.LANES=hw["lanes"]
        slots=out/"startup-slots"
        slots.mkdir()
        for i in range(2):
            (slots/str(i)).touch()
        def play(job):
            d=out/f"branch-{job['index']:04d}"
            d.mkdir()
            stat=execution.run_logged([str(ROOT/p["python"]),"-B",str(ROOT/"benchmarks/correction_returns/branch.py"),
                                       str(path),str(job["index"])],d/"execution",job["index"]%hw["workers"],
                                      timeout=p["branchWallSeconds"],slot_fd=fd)
            assert stat["returncode"]==0,job
            r=read(d/"result.json")
            ref,=[j for j in old["jobs"] if all(j[k]==job[k] for k in ("parent","repeat","opponent","seed")) and j["action"]==0]
            orig=read(ROOT/old["output"]/f"branch-{ref['index']:04d}"/"result.json")
            assert r["job"]==job and r["receipt"]==orig["receipt"] and r["status"]==orig["status"]=="complete"
            def metrics(x):
                won=x["result"]==("1-0" if p["cases"][str(job["parent"])]["side"]=="white" else "0-1")
                draw=x["result"]=="1/2-1/2"
                return [1. if won else .5 if draw else 0.,*(int(won or draw or x["plies"]>2*k) for k in (3,5,10))]
            return dict(job=job,control=ref["index"],original=metrics(orig),alternative=metrics(r),
                        reason=r["reason"],suffixPlies=r["plies"],controlSha=sha(ROOT/old["output"]/f"branch-{ref['index']:04d}"/"result.json"))
        # Fixed lane-to-thread ownership even on a host that awards fewer than eight lanes.
        def lane(i):
            return [play(j) for j in p["jobs"][i::hw["workers"]]]
        with ThreadPoolExecutor(hw["workers"]) as pool:
            rows=[r for batch in pool.map(lane,range(hw["workers"])) for r in batch]
        verify(checks)
        assert len(rows)==len(p["jobs"])==8
        save(out/"comparisons.json",sorted(rows,key=lambda r:r["job"]["index"]))


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--plan",type=Path,required=True)
    main(parser.parse_args().plan.resolve())

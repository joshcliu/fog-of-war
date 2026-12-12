"""Measure the cost of the two-type recurrence on a fixed set of archived chess trees."""
import json
from pathlib import Path
import statistics
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha

FIXTURES = ROOT/"benchmarks/plans/sketch5-compiled-reach-build-2026-11-14-rc1.json"
NATIVE = ROOT/".build/local-persistent-opponent-rust-2026-11-16-v1/native"
PYTHON = ROOT/".build/misty-macos-descendant-diagnostic-v1/venv/bin/python"


def measure(mode, case):
    sys.path.insert(0,str(NATIVE))
    import fow_rust
    from benchmarks.packed_reach.probe import setup
    g=read(case)
    e,_=setup(g,False)
    if mode=="typed":
        fow_rust.EqEngine.enable_root_opponent_type()
    args=g["roots"],g["perspective"],g["weights"]
    for _ in range(12):
        e.equilibrium_pass_reach_weighted(*args)
    start=time.process_time_ns()
    for _ in range(100):
        e.equilibrium_pass_reach_weighted(*args)
    print(json.dumps(dict(mode=mode,case=case,seconds=(time.process_time_ns()-start)*1e-9,nodes=len(g["nodes"]))))


def review():
    spec=read(FIXTURES)
    out=ROOT/"results/local-native-persistent-opponent-fixed-cost-2026-11-16-v1"
    out.mkdir(exist_ok=False)
    records=[]
    for case in spec["cases"]:
        assert sha(ROOT/case)==spec["hashes"][case]
        samples={"off":[],"typed":[]}
        for order in (("off","typed"),("typed","off"),("off","typed")):
            for mode in order:
                result=subprocess.run([PYTHON,"-B",__file__,mode,case],check=True,capture_output=True,text=True)
                samples[mode].append(json.loads(result.stdout)["seconds"])
        ratio=statistics.median(samples["typed"])/statistics.median(samples["off"])
        records.append(dict(case=case,sha256=spec["hashes"][case],secondsPer100Passes=samples,typedOverOriginal=ratio))
    summary=dict(treeCount=len(records),medianFactor=statistics.median(r["typedOverOriginal"] for r in records),trees=records,
                 native=sha(next((NATIVE/"fow_rust").glob("*.so"))))
    save(out/"review.json",summary)
    print(summary["treeCount"],summary["medianFactor"])


if __name__=="__main__":
    if len(sys.argv)==3:
        measure(sys.argv[1],sys.argv[2])
    else:
        with compute_slot("compare equal-work native solve costs on archived chess trees"):
            review()

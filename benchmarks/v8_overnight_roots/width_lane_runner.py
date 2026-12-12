"""Launch the archived Linux brain's timed preflight on an admitted playing lane."""
import shutil
import sys
from pathlib import Path
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.v8_overnight_roots import width_preflight as probes

grid,field,wide=probes.grid,probes.field,probes.wide


def qualify(p,out):
    brain=ROOT/p["archivedWidth"]/"brain"
    sha=p["remoteHashes"][p["archivedWidth"]+"/brain"]
    assert grid.engine.digest(brain)==sha
    shutil.copy2(brain,out/"brain")
    alloc=field.bank.shared.hardware(p["resources"],p["resources"]["maximumWorkers"])
    lanes=field.bank.shared.bounded.LANES=alloc["lanes"]
    field.save(out/"mechanics-allocation.json",alloc)
    command=[sys.executable,"-Bu",probes.__file__,ROOT/"benchmarks/plans"/(p["id"]+".json"),"--timed-probes"]
    receipt=field.bank.shared.bounded.run_logged(command,out/"mechanics-worker",0,timeout=600)
    assert receipt["returncode"]==0,"Timed preflight failed; inspect mechanics-rows.jsonl and mechanics-worker/stderr.txt"
    field.save(out/"root-mechanics.json",field.read(out/"mechanics-rows.json"))
    return dict(brain=sha,sourceParent=p["archivedWidth"],qualificationLane=lanes[0])


if __name__=="__main__":
    path=Path(sys.argv[1]).resolve()
    p=field.read(path)
    limit=field.bank.shared.limited_bot
    with (field.bank.compute_slot(p["id"]),
          patch.object(field.bank.shared,"limited_bot",lambda parent,d,n,log:limit(parent,d,1,log)),
          patch.multiple(grid,build=qualify,roster=wide.roster,summarize=wide.summarize,__file__=probes.__file__)):
        grid.run(p,path)

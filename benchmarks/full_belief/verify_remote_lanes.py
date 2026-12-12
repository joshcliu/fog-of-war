"""Verify that Sketch5 applies the requested worker ceiling before launching jobs."""
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.continual_search.resources import hardware
from benchmarks.full_belief.check_lane_limit import check
from benchmarks.submission_composition.study import read,save,sha

if __name__=="__main__":
    plan_path=Path(sys.argv[1])
    plan=read(plan_path)
    with compute_slot(plan['id']):
        assert all(sha(ROOT/k)==v for k,v in plan["hashes"].items())
        check()
        hw=hardware(plan["resources"],48)
        lanes=hw["lanes"]
        assert 0<len(lanes)<=32 and len({c for lane in lanes for c in lane})==4*len(lanes)
        out=ROOT/plan["output"];out.mkdir()
        save(out/"review.json",dict(requestedTasks=48,registeredCeiling=32,allocatedLanes=len(lanes),
                                    childrenStarted=0,protocol=sha(plan_path),tests=4,hardware=hw))

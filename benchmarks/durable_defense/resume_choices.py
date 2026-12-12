"""Resume unmeasured positions with a fresh process for each one-time engine bootstrap."""
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
import json
import os
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.durable_defense.choose_moves import run_case
from benchmarks.compute_slot import compute_slot

if __name__=="__main__":
    repair=json.loads(Path(sys.argv[1]).read_text())
    plan=json.loads((ROOT/repair["study"]).read_text())
    with compute_slot(repair["id"]):
        for name,digest in {**plan["hashes"],**plan["remoteHashes"],**repair["hashes"],**repair["prior"]}.items():
            assert sha256((ROOT/name).read_bytes()).hexdigest()==digest,name
        out=ROOT/"results"/repair["id"]
        out.mkdir(exist_ok=False)
        done=set()
        for name in repair["prior"]:
            data=(ROOT/name).read_bytes()
            case=json.loads(data)["parent"]
            assert Path(name).name==f"choice-{case:03d}.json" and case not in done
            (out/Path(name).name).write_bytes(data)
            done.add(case)
        cpus=sorted(os.sched_getaffinity(0))
        n=min(4,len(cpus))
        args=[(c,plan["discovery"],{**plan["hashes"],**plan["remoteHashes"]},[cpus[c["index"]%n]])
              for c in plan["cases"].values() if c["index"] not in done]
        with ProcessPoolExecutor(n,max_tasks_per_child=1) as pool:
            for row in pool.map(run_case,args):
                with (out/f"choice-{row['parent']:03d}.json").open("x") as fh:
                    json.dump(row,fh,allow_nan=False)
        assert len(list(out.glob("choice-*.json")))==len(plan["cases"])
        print("sealed",len(done),"previous and",len(args),"remaining private choices")

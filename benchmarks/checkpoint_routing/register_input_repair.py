"""Place post-fetch audits in the transferable input manifest, preserving their original bytes."""
from datetime import datetime,timezone
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha

if __name__ == "__main__":
    with compute_slot("register private-position provenance repair"):
        name="sketch5-checkpoints-by-position-2026-11-17-v1"
        source=ROOT/"benchmarks/plans"/(name+".json")
        p=read(source)
        fail=ROOT/p["output"]
        state=read(ROOT/"results/remote-jobs"/name/"state.json")
        assert state["status"]=="failed" and state["exitCode"]!=0
        assert read(fail/"protocol.json")==p and "No such file" in read(fail/"failure.json")["error"]
        assert not list(fail.glob("query-*")) and not list(fail.glob("branch-*"))
        p["id"]=name[:-2]+"v2"
        p["output"]="results/"+p["id"]
        p["seedBase"]+=1000000
        folder=ROOT/"results/local-checkpoints-by-position-2026-11-17-v2"
        folder.mkdir(exist_ok=False)
        old_hashes=dict(p["remoteHashes"])
        copied={}
        for original,expected in old_hashes.items():
            if original.endswith("/independent-review.json"):
                src=ROOT/original
                dst=folder/(src.parent.name+".json")
                with dst.open("xb") as f:f.write(src.read_bytes())
                assert sha(dst)==expected
                dest=str(dst.relative_to(ROOT))
                copied[original]=dest
                p["hashes"][dest]=expected
                del p["remoteHashes"][original]
        assert len(copied)==4
        note=dict(original=sha(source),failedBeforeSearch=True,unattemptedCases=len(p["cases"]),copied=copied,
                  previousJob=name,originSelection="same sealed outcome-blind positions",proposalAndContinuationSeedBase=p["seedBase"],
                  remotePrecheck=dict(checked=3449,digestMismatches=0,missing=sorted(copied)),registeredAt=datetime.now(timezone.utc).isoformat())
        save(folder/"amendment.json",note)
        for f in (source,Path(__file__),Path(__file__).with_name("remote_inputs.py"),folder/"amendment.json"):
            p["hashes"][str(f.relative_to(ROOT))]=sha(f)
        p["inputAmendment"]=str((folder/"amendment.json").relative_to(ROOT))
        save(ROOT/"benchmarks/plans"/(p["id"]+".json"),p)
        print(p["id"],p["seedBase"],len(p["remoteHashes"]))

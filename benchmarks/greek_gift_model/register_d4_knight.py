"""Register a fresh full-game test of the decision that differs on identical White views."""
from hashlib import sha256
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from benchmarks.greek_gift_model.qualify_opening import HERE, ROOT, read, save
from benchmarks.greek_gift_model.register_response import digest
from benchmarks.greek_gift_model.d4_knight_study import validate_trigger


def main():
    design=HERE/"d4_knight_protocol.json"
    p=read(design)
    prior=read(ROOT/"benchmarks/plans/sketch5-v7-d4-search-allocation-2026-11-22-v1.json")
    for key in ("stockfish","reserveBrain","modelPython","frozenExperiment","remoteHashes","resources"):
        p[key]=prior[key]
    p["output"]="results/"+p["id"]
    p["mistyArchive"]="results/sketch5-fogitos-ep-repair-2026-11-05-v1/fogitos-v4.zip"
    p["remoteHashes"][p["mistyArchive"]]=digest(ROOT/p["mistyArchive"])
    assert digest(ROOT/"dist/fogitos-v4.zip")==p["remoteHashes"][p["mistyArchive"]]
    paths=[design,HERE/"d4_knight_study.py",HERE/"hidden_development.py",HERE/"d4_allocation_study.py",
           HERE/"build_d4_allocation.py",HERE/"play_opening.py",HERE/"register_response.py",HERE/"qualify_opening.py",
           Path(__file__).resolve(),ROOT/"benchmarks/submission_composition/study.py",ROOT/"benchmarks/v6_live_forks/controller.py",
           ROOT/"scripts/remote_compute.py",ROOT/"scripts/remote_worker.py"]
    p["hashes"]={str(f.relative_to(ROOT)):digest(f) for f in paths}
    p["expectedHiddenReplies"]=sorted(validate_trigger(p))
    plan=ROOT/"benchmarks/plans"/(p["id"]+".json")
    for other in plan.parent.glob("*.json"):
        if other!=plan:
            assert not any(str(p[k]) in other.read_text() for k in ("firstSeed","safetySeed"))
    save(plan,p)
    print(p["id"],len(p["expectedHiddenReplies"]),"legal hidden replies")


if __name__=="__main__":
    main()

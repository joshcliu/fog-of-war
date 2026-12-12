"""Pin release sources and the normal v7 runtime before collecting new outcomes."""
from pathlib import Path
from zipfile import ZipFile
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.greek_gift_model.qualify_opening import HERE, read, save
from benchmarks.greek_gift_model.register_response import digest
from hashlib import sha256


def main():
    design=HERE/"d4_search_allocation.json"
    p=read(design)
    prior_path=ROOT/"benchmarks/plans/sketch5-v7-greek-opening-response-2026-11-21-v2.json"
    old=read(prior_path)
    for key in ("stockfish","reserveBrain","modelPython","frozenExperiment","remoteHashes"):
        p[key]=old[key]
    p["resources"]=dict(old["resources"],maximumWorkers=36)
    p["output"]="results/"+p["id"]
    deps=[design,HERE/"d4_allocation_study.py",HERE/"build_d4_allocation.py",Path(__file__).resolve(),
          HERE/"play_opening.py",HERE/"qualify_opening.py",HERE/"register_response.py",
          ROOT/"benchmarks/v6_live_forks/controller.py",ROOT/"scripts/remote_worker.py",ROOT/"scripts/remote_compute.py"]
    p["hashes"]={str(f.relative_to(ROOT)):digest(f) for f in deps}
    with ZipFile(ROOT/"dist/fogitos-v7-tactical32.zip") as archive:
        for name in archive.namelist():
            if name.startswith("native/") and not name.endswith("/"):
                f=ROOT/p["frozenExperiment"]/"sources"/Path(name).name
                h=sha256(archive.read(name)).hexdigest()
                assert digest(f)==h
                p["remoteHashes"][str(f.relative_to(ROOT))]=h
    plan=ROOT/"benchmarks/plans"/(p["id"]+".json")
    for path in plan.parent.glob("*.json"):
        if path!=plan:
            data=path.read_text()
            assert all(str(p[k]) not in data for k in ("probeSeed","safetySeed","firstSeed"))
    save(plan,p)
    print(plan)


if __name__=="__main__":
    main()

"""Freeze the qualified opening book and Linux match inputs together."""
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile

ROOT=Path(__file__).resolve().parents[2]
HERE=Path(__file__).resolve().parent


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    p=json.loads((HERE/"response_protocol.json").read_bytes())
    previous=ROOT/"benchmarks/plans/sketch5-v6-tactical-sampler-200-2026-11-21-v1.json"
    old=json.loads(previous.read_bytes())
    local=ROOT/"results/greek-gift-opening-book-2026-11-21-v1"
    audit=json.loads((local/"validation.json").read_bytes())
    assert audit["black"]["passes"] and len(audit["black"]["games"])==24
    book=local/"book.json"
    p.update(output="results/"+p["id"],blackQualification=True,qualificationSHA256=digest(local/"validation.json"),
             book=json.loads(book.read_bytes()),bookSHA256=digest(book))
    for key in ("stockfish","reserveBrain","modelPython","resources","frozenExperiment"):
        p[key]=old[key]
    p["hashes"]={str(path.relative_to(ROOT)):digest(path) for path in (
        previous, HERE/"response_protocol.json", HERE/"book_protocol.json", HERE/"play_opening.py",
        HERE/"opening_book.py",HERE/"qualify_opening.py",Path(__file__).resolve(),
        ROOT/"benchmarks/opening_population/policy.py",ROOT/"scripts/remote_worker.py",ROOT/"scripts/remote_compute.py")}
    # Reuse the verified deployment's runtime and Linux artifacts; no model training in this run.
    p["remoteHashes"]=old["remoteHashes"]
    with ZipFile(ROOT/"dist/fogitos-v7-tactical32.zip") as z:
        for member,source in (("bin/brain",p["frozenExperiment"]+"/brain"),
                              ("bin/stockfish14",p["stockfish"]),("model/0.npz",p["frozenExperiment"]+"/model/0.npz"),
                              ("model/1.npz",p["frozenExperiment"]+"/model/1.npz"),
                              ("player.py","benchmarks/v5_deadline_reserve/player.py")):
            assert hashlib.sha256(z.read(member)).hexdigest()==p["remoteHashes"][source],member
    assert read_seeds_are_fresh(p)
    path=ROOT/"benchmarks/plans"/(p["id"]+".json")
    with path.open("x") as f:
        json.dump(p,f,indent=2,sort_keys=True);f.write("\n")
    print(path)


def read_seeds_are_fresh(plan):
    for path in (ROOT/"benchmarks/plans").glob("*.json"):
        data=path.read_text()
        if any(str(seed) in data for seed in (plan["safetySeed"],plan["firstSeed"])):
            return False
    return True


if __name__=="__main__":
    main()

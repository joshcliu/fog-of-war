"""Pin the qualified opening policy, shadow receipts, opponents and match runner."""
from pathlib import Path
import sys
from zipfile import ZipFile
from hashlib import sha256

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.greek_gift_model.qualify_black_repertoire import DEST, DESIGN, HERE
from benchmarks.greek_gift_model.prepare_defense import hash_file, read, save
from benchmarks.greek_gift_model.black_repertoire_smoke import OUT as SMOKE


def main():
    plan=read(DESIGN)
    earlier=read(ROOT/"benchmarks/plans/sketch5-v7-fitted-clock-reserve-2026-11-22-v3.json")
    for key in ("remoteHashes","resources","stockfish","modelPython","frozenExperiment","mistyArchive","reserveBrain"):
        plan[key]=earlier[key]
    plan["resources"]["maximumWorkers"]=16
    plan["output"]="results/"+plan["id"]
    plan["table"]=str((DEST/"table.json").relative_to(ROOT))
    plan["qualification"]=str((DEST/"qualification.json").relative_to(ROOT))
    assert read(DEST/"qualification.json")["qualifies"] and read(SMOKE/"result.json")["table"]==hash_file(DEST/"table.json")
    selected=read(ROOT/"submission/selected/current.json")
    with ZipFile(ROOT/selected["archive"]) as release:
        for member,dest in (("player.py","benchmarks/v5_deadline_reserve/player.py"),
                            ("bin/brain",plan["frozenExperiment"]+"/brain"),("bin/stockfish14",plan["stockfish"]),
                            ("model/0.npz",plan["frozenExperiment"]+"/model/0.npz"),("model/1.npz",plan["frozenExperiment"]+"/model/1.npz")):
            assert sha256(release.read(member)).hexdigest()==plan["remoteHashes"][dest]
    files=[DESIGN,DEST/"table.json",DEST/"qualification.json",DEST/"natural-exposure.json",SMOKE/"result.json",
           ROOT/"vendor/mit-starter/baseline.py",Path(__file__).resolve()]
    files.extend(HERE/f for f in ("black_repertoire.py","build_black_repertoire.py","black_repertoire_smoke.py",
                 "black_repertoire_exposure.py","qualify_black_repertoire.py","repertoire_isolation.py","black_repertoire_study.py"))
    plan["hashes"]={**earlier["hashes"], **{str(p.relative_to(ROOT)):hash_file(p) for p in files}}
    dest=ROOT/"benchmarks/plans"/(plan["id"]+".json")
    for p in dest.parent.glob("*.json"):
        if p!=dest:
            assert all(str(plan[k]) not in p.read_text() for k in ("probeSeed","safetySeed","firstSeed"))
    save(dest,plan)
    print(dest, len(plan["hashes"]),len(plan["remoteHashes"]))


if __name__=="__main__":
    main()

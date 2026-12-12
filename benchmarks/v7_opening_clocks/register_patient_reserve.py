"""Register new seeds for the identical candidate after diagnosing the referee interruption."""
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.greek_gift_model.prepare_defense import hash_file, read, save, compute_slot
from benchmarks.v7_opening_clocks.patient_reserve import test_stop


def main():
    design=Path(__file__).with_name("patient_reserve_protocol.json")
    amendment=read(design)
    previous="sketch5-v7-fitted-clock-reserve-2026-11-22-v3"
    p=read(ROOT/"benchmarks/plans"/(previous+".json"))
    old=ROOT/p["output"]
    assert read(old/"result.json")["status"]=="execution failure"
    assert len(list((old/"match").glob("*/audited.json")))==140
    p.update(amendment)
    p["output"]="results/"+p["id"]
    p["previousBuild"]=str(old.relative_to(ROOT))
    p["resources"]["maximumWorkers"]=16
    p["fixedBinary"]=read(old/"build.json")["brain"]
    for path in (old/"build.json",old/"brain"):
        p["remoteHashes"][str(path.relative_to(ROOT))]=hash_file(path)
    assert hash_file(old/"brain")==p["fixedBinary"]
    fixture=ROOT/"results/local-v7-clock-stop-recovery-contract-2026-11-22-v1.json"
    save(fixture,dict(tests=test_stop()))
    for path in (design,Path(__file__).resolve(),design.with_name("patient_reserve.py"),
                 ROOT/"benchmarks/greek_gift_model/repertoire_isolation.py",fixture):
        p["hashes"][str(path.relative_to(ROOT))]=hash_file(path)
    dest=ROOT/"benchmarks/plans"/(p["id"]+".json")
    for other in dest.parent.glob("*.json"):
        if other!=dest:
            assert all(str(p[k]) not in other.read_text() for k in ("probeSeed","safetySeed","firstSeed"))
    save(dest,p)
    print(dest)


if __name__=="__main__":
    with compute_slot("Check delayed freeze handling and freeze fresh evaluation seeds"):
        main()

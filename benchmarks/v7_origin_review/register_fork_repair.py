"""Verify both serializations before using the archived file checksum for enrollment."""
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
PLANS=ROOT/"benchmarks/plans"
OLD="sketch5-v7-origin-forks-96-2026-11-23-v2"
NEW="sketch5-v7-origin-forks-96-2026-11-23-v3"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def register():
    plan=json.loads((PLANS/(OLD+".json")).read_bytes())
    archive=ROOT/plan["parentStudy"]/"protocol.json"
    registered=PLANS/(archive.parent.name+".json")
    assert sha(registered)==plan["parentProtocolHash"] and json.loads(registered.read_bytes())==json.loads(archive.read_bytes())
    plan.update(id=NEW,output="results/"+NEW,parentProtocolHash=sha(archive),
                registeredProtocolHash=sha(registered),
                administrativeRevision="V2 stopped at the parent byte hash before enrollment or play. The archived sorted-key JSON and registered JSON compare equal in every field. Verify both digests and apply the identical selector, seeds, frozen actors and terminal analysis.")
    plan["remoteHashes"][str(archive.relative_to(ROOT))]=sha(archive)
    plan["hashes"][str(Path(__file__).resolve().relative_to(ROOT))]=sha(Path(__file__))
    target=PLANS/(NEW+".json")
    if target.exists():
        assert json.loads(target.read_bytes())==plan
    else:
        with target.open("x") as f:
            json.dump(plan,f,indent=2)
            f.write("\n")


if __name__=="__main__":
    register()

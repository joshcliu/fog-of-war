"""Pin complete transfer examples and the two published policy checkpoints before GPU fitting."""
from hashlib import sha256
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.greek_gift_model.transfer_data import DESIGN,DEST,HERE,read,save


def main():
    design=read(DESIGN)
    data=read(DEST/"data.json")
    assert len(data["roster"])==3334 and sum(r["version"]==30 for r in data["roster"])==508
    source=ROOT/"benchmarks/plans/sketch5-public-prior-foundation-2026-11-12-v2.json"
    models=read(source)["models"]
    paths=[DESIGN,HERE/"transfer_data.py",HERE/"transfer_fit.py",Path(__file__).resolve(),DEST/"data.json",source,
           ROOT/"benchmarks/public_policy/learning_model.py",ROOT/"benchmarks/public_policy/learning_data.py",
           ROOT/"benchmarks/public_policy/learning_fit.py",ROOT/"benchmarks/public_policy/learning_metrics.py",
           ROOT/"scripts/remote_worker.py",ROOT/"scripts/remote_compute.py"]
    pins={str(p.relative_to(ROOT)):sha256(p.read_bytes()).hexdigest() for p in paths}
    plan=dict(id=design["id"],output="results/"+design["id"],input=str(DEST.relative_to(ROOT)),models=models,
              hashes=pins|data["sha256"],remoteHashes={m["path"]:m["sha256"] for m in models},
              resources="One 8-GiB-capped GPU under the existing 32-GiB aggregate RSS supervisor; reuse the same encoded training set for both seeds before switching seats. Four equal-update fits.")
    save(ROOT/"benchmarks/plans"/(design["id"]+".json"),plan)
    print(plan["id"], data["counts"])


if __name__=="__main__":
    main()

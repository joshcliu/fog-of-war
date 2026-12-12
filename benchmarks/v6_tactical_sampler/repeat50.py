"""Play a fresh 50 games per sampler with the exact artifacts from the 24-game study."""
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.v6_tactical_sampler import games, match_audit

def run(path):
    p = games.read(path)
    shared = games.shared
    assert games.state() == 1
    assert p["pairs"] == 25 and p["clock"] == [180, 2]
    pins = p["hashes"] | p["remoteHashes"]
    for name, digest in pins.items():
        if shared.sha(ROOT / name) != digest:
            raise ValueError(f"Frozen input changed: {name}")

    source = ROOT / p["frozenExperiment"]
    out = ROOT / p["output"]
    out.mkdir(exist_ok=False)
    shutil.copyfile(path, out / "protocol.json")
    # The production player resolves its worker and model beneath the run directory.
    # Copy only the frozen inputs it opens, verifying both ends.
    for name in ("brain", "model/0.npz", "model/1.npz"):
        (out / name).parent.mkdir(exist_ok=True)
        shutil.copy2(source / name, out / name)
        assert shared.sha(out / name) == pins[str((source / name).relative_to(ROOT))]

    alloc = shared.hardware(p["resources"], p["resources"]["maximumWorkers"])
    shared.save(out / "allocation.json", alloc)
    lanes = shared.bounded.LANES = alloc["lanes"]
    assert len(lanes) >= 2
    (out / "slots").mkdir()
    for i in range(6):
        (out / "slots" / str(i)).touch()
    safe = games.stage(p, path, "safety", lanes)
    if not safe["clean"]:
        shared.save(out / "result.json", dict(status="stopped on a safety forfeit", safety=safe))
        return
    normal = games.stage(p, path, "match", lanes)
    match_audit.main(out)
    audit = games.read(out / "independent-audit.json")["match"]
    for arm in p["arms"]:
        totals = audit["arms"][arm]["totals"]
        assert totals["played"] == normal["arms"][arm]["games"] == 50
        assert totals["points"] == normal["arms"][arm]["points"]
        assert totals["forfeits"] == normal["arms"][arm]["forfeits"]
    for name in ("brain", "model/0.npz", "model/1.npz"):
        assert shared.sha(out / name) == pins[str((source / name).relative_to(ROOT))]
    assert shared.sha(ROOT / p["reserveBrain"]) == pins[p["reserveBrain"]]
    assert shared.sha(ROOT / p["stockfish"]) == pins[p["stockfish"]]
    tactical = normal["arms"]["tactical"]
    shared.save(out / "result.json", dict(
        status="complete", match=normal, safety=safe, lanes=len(lanes),
        targetScore=37.5, tacticalReachedTarget=tactical["points"] >= 37.5,
        samplerActive=tactical["changed"] > 0, matchedOutcomes=audit["matchedSeatOutcomes"]))

if __name__ == "__main__":
    with compute_slot("50 fresh games per fixed 32-root sampler versus Fogitos v6"):
        run(Path(sys.argv[1]).resolve())

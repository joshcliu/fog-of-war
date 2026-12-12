"""Register an independent replication of the frozen Black board-weight rule."""
import hashlib
import json
from pathlib import Path

from benchmarks.v7_fresh_grid.register import fresh_openings

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PLANS = ROOT / "benchmarks/plans"
PILOT = "sketch5-v8-black-board-rules-2026-11-25-v1"
JOB = "sketch5-v8-black-weight-replication-2026-11-25-v1"
FIRST_SEED = 790510011
OPENING_SEED = 790000127


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def register():
    target = PLANS / (JOB + ".json")
    if target.exists():
        raise FileExistsError(target)
    pilot_path = PLANS / (PILOT + ".json")
    pilot = json.loads(pilot_path.read_bytes())
    artifact = Path(pilot["output"])
    old_build = json.loads((ROOT / artifact / "build.json").read_bytes())
    remote_files = {**pilot["remoteHashes"], **pilot["hashes"],
                    str(pilot_path.relative_to(ROOT)): digest(pilot_path),
                    str(artifact / "build.json"): digest(ROOT / artifact / "build.json"),
                    str(artifact / "brain"): old_build["binary"]}
    assert digest(ROOT / artifact / "brain") == old_build["binary"]
    lines = []
    seed = OPENING_SEED
    while len(lines) < 192:
        for opening in fresh_openings(seed):
            if opening not in lines:
                lines.append(opening)
        seed += 1
    origins = [dict(seed=FIRST_SEED + i*4096, opening=lines[i//2] if i%2 else []) for i in range(384)]
    plan = {key: pilot[key] for key in (
        "clock", "example", "frozenExperiment", "modelPython", "opponent", "release",
        "stockfish", "resources", "hypothesis", "intervention", "checks")}
    plan.update(
        id=JOB, runner=str((HERE/"study.py").relative_to(ROOT)), output="results/" + JOB,
        archivedBrain=str(artifact / "brain"), pilot=str(pilot_path.relative_to(ROOT)),
        hashes={str(path.relative_to(ROOT)): digest(path) for path in HERE.glob("*.py")},
        remoteHashes=remote_files, qualificationSeed=790000121, bootstrapSeed=790000123,
        openingSeed=OPENING_SEED, minimumPairs=160, origins=origins,
        design="384 fresh seeded v7-v7 origins, half natural and half distinct four-ply starts. Use the pilot's archived Linux engine, private decision test, turn schedule and single-intervention clone runner without modification. Both branches include the readout cost on Black's clock. Ordinary v7 continues from each chosen move. Unselected origins finish normally. No extensions or repeat seeds.",
        analysis="Primary unit is one selected origin. Compute terminal Black score difference between robust and native branches, counting draws as half. Use 10,000 paired bootstrap resamples and the pilot's 95% interval. Qualification requires all 384 origins closed, at least 160 selected, lower bound strictly above zero, zero forfeits including unselected games, and passed provenance and fork checks. Report the two opening strata, improved/worsened/unchanged outcomes, and paired gain per started origin assigning zero to games without a change. Do not pool the pilot, select a shadow rule or use strata to choose a winner. Qualification supports a subsequent full-cost Black playing match against v7. Pilot, qualification and replay fixtures do not count as new outcomes.")
    with target.open("x") as f:
        json.dump(plan, f, indent=2)
        f.write("\n")
    print(target)


if __name__ == "__main__":
    register()

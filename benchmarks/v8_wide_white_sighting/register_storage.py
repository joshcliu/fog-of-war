"""Seal the independent rerun after the November 25 evidence-volume failure."""
from pathlib import Path
import json
from unittest.mock import patch

from benchmarks.v7_belief_tail.engine_study import digest
from benchmarks.v7_fresh_grid import register as starts
from benchmarks.v8_wide_white_sighting import register as original

ROOT = starts.ROOT
JOB = original.JOB[:-2] + "v2"


def main():
    target = starts.PLANS / (JOB + ".json")
    if target.exists():
        raise FileExistsError(target)
    p = json.loads(original.TARGET.read_bytes())
    previous = Path(p["output"])
    for name in ("brain", "color-brain", "brain-sighting", "sighting-player", "build.json", "result.json"):
        path = previous / name
        p["remoteHashes"][str(path)] = digest(ROOT / path)
    runner = Path("benchmarks/v8_wide_white_sighting/storage_rerun.py")
    for path in [runner, Path(__file__).relative_to(ROOT), original.TARGET.relative_to(ROOT), Path("scripts/remote_compute.py")]:
        p["hashes"][str(path)] = digest(ROOT / path)
    lines = []
    opening_seed = 901830013
    with patch.object(starts, "TARGET", target):
        batch = 0
        while len(lines) < 100:
            for line in starts.fresh_openings(opening_seed + batch):
                if line not in lines and len(lines) < 100:
                    lines.append(line)
            batch += 1
    p.update(id=JOB, output="results/" + JOB, after=original.JOB, runner=str(runner),
             frozenSightingStudy=str(previous), openingSeed=opening_seed, firstSeed=901610001,
             probeSeed=901720019, bootstrapSeed=901720021, openings=[o for line in lines for o in ([], line)],
             storage={"minimumDurableMiB":512, "minimumTemporaryMiB":1024, "liveDirectory":"/dev/shm",
                      "publication":"Copy, hash-verify, and atomically publish each closed fixture. Keep its live copy through storage pressure."},
             amendment="Independent 400-game rerun. Use the identical archived candidate/control binaries and wrappers and all original gates. Preserve all old outcomes, including the three telemetry-write forfeits. Fresh seeds and prescribed prefixes; report separately. Isolate live logs from the durable results volume and backpressure admissions and archive writes.")
    with target.open("x") as f:
        json.dump(p, f, indent=2)
        f.write("\n")


if __name__ == "__main__":
    main()

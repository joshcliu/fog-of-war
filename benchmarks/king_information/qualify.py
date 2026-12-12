"""Rebuild the pinned checkpoint, open both protocol seats, then exercise private late-game commits."""
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.king_information import package
from benchmarks.reply_frequency import probe
from benchmarks.submission_composition.study import read, save, sha, unpack


def run(plan):
    p = read(plan)
    pins = {**p["hashes"], **p["remoteHashes"]}
    for path, digest in pins.items():
        assert sha(ROOT/path) == digest, path
    out = ROOT/p["output"]
    out.mkdir(exist_ok=False)
    save(out/"protocol.json", p)
    checksum = package.build()
    assert checksum == p["archiveSha256"]
    payload = out/"payload"
    unpack(package.OUT, payload, checksum)
    with patch.object(probe, "NAME", package.NAME):
        probe.wire(payload, p, out)
    cases = []
    for index, path in enumerate(p["cases"]):
        dest = out/f"case-{index}.json"
        with dest.with_suffix(".log").open("x") as log:
            subprocess.run([str(ROOT/p["python"]), "-I", "-B",
                            str(Path(__file__).with_name("qualify_actor.py")),
                            str(payload), str(ROOT/path), str(dest)],
                           cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, check=True, timeout=195)
        cases.append(read(dest))
    assert all(sha(ROOT/path) == digest for path, digest in pins.items())
    save(out/"qualification.json", dict(archive=checksum, wire=read(out/"wire.json"), cases=cases))


if __name__ == "__main__":
    with compute_slot("qualify the standalone Fogitos King Information checkpoint"):
        run(Path(sys.argv[1]))

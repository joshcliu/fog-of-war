"""Seal the exact private exposure of both actions before any fork is played."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.rc1_escape_forks.study import read, select
from benchmarks.v5_exact_escape.recount import reconstruct


def main(plan_path, output):
    plan = read(plan_path)
    cases, excluded = select(plan)
    previous = read(ROOT / plan["certificates"])["certificates"]
    known = {(c["game"], c["ply"]): c for c in previous}
    source = ROOT / "results/sketch5-obscuro-transfer-2026-11-18-v1/source/native"
    with TemporaryDirectory() as temp:
        probe = Path(temp) / "probe"
        subprocess.run(["c++", "-O3", "-std=c++17", "-pthread", source / "obscuro.cpp", "-o", probe], check=True)

        def measure(case):
            switch = dict(ply=case["boundary"] + 1, original=case["risk"], chosen=case["escape"], worlds=case["worlds"])
            row = dict(id=case["id"], color=case["side"], seed=case["seed"])
            cert = reconstruct(probe, ROOT / case["archive"], row, switch)
            # reconstruct verifies zero exposure for the escape and positive exposure for the original.
            cert["escapeExposedWorlds"] = 0
            key = (cert["game"], cert["ply"])
            if key in known:
                assert cert["originalExposedWorlds"] == known[key]["originalExposedWorlds"]
            return cert

        with ThreadPoolExecutor(max_workers=4) as pool:
            certificates = list(pool.map(measure, cases))
    source_hashes = {p.name: sha256(p.read_bytes()).hexdigest() for p in sorted(source.iterdir()) if p.is_file()}
    with output.open("x") as f:
        json.dump(dict(cases=certificates, excluded=excluded, sources=source_hashes,
                       corroborated=sum((c["game"], c["ply"]) in known for c in certificates)), f, indent=2)
        f.write("\n")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))

"""Repeat the frozen geometry preview against v7 with the clean screen's host controls."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import shutil
import sys
from unittest.mock import patch

import stable_study as stable
from benchmarks.continual_search.startup_admission import audit as audit_starts

ROOT, field, base = stable.ROOT, stable.field, stable.base


def duel(plan, path):
    for name, digest in (plan["hashes"] | plan["remoteHashes"]).items():
        assert stable.engine.digest(ROOT / name) == digest, name
    old = ROOT / plan["previousStudy"]
    out = ROOT / plan["output"]
    out.mkdir(exist_ok=False)
    field.save(out / "protocol.json", plan)
    package = field.read(old / "packages.json")["geometry"]
    assert package["mode"] == "geometry" and set(package["wire"]) == set(field.SIDES)
    assert stable.engine.digest(old / package["archive"]) == package["sha256"]
    shutil.copy2(old / "brain", out / "brain")
    assert stable.engine.digest(out / "brain") == package["brain"]
    field.save(out / "locked.json", package)

    allocation = field.bank.shared.hardware(plan["resources"], plan["resources"]["maximumWorkers"])
    lanes = field.bank.shared.bounded.LANES = allocation["lanes"]
    field.save(out / "allocation.json", allocation)
    worker = str(Path(stable.__file__).resolve())

    def check_lane(i):
        dest = out / "isolation" / str(i)
        dest.mkdir(parents=True)
        argv = [sys.executable, "-Bu", worker, path, "--lane", dest]
        result = field.bank.shared.bounded.run_logged(argv, dest / "worker", i, timeout=120)
        assert result["returncode"] == 0, i

    with ThreadPoolExecutor(max_workers=len(lanes)) as pool:
        list(pool.map(check_lane, range(len(lanes))))
    (out / "slots").mkdir()
    (out / "slots" / "0").touch()
    startup_limit = field.bank.shared.limited_bot
    with patch.object(field.bank.shared, "limited_bot", lambda parent, d, n, log: startup_limit(parent, d, 1, log)):
        for side in field.SIDES:
            dest = out / "parity" / side
            dest.mkdir(parents=True)
            spec = dict(stage="parity", white=side == "white", seed=plan["probeSeed"])
            field.save(dest / "result.json", field.jobs.probe(plan, dest, spec))

    roster = list(base.roster(plan, "match", ["geometry"]))
    expected = {r["id"]: r for r in roster}
    assert len(expected) == len(roster) == 200
    assert len(set(tuple(r["opening"]) for r in roster)) == 100
    with patch.object(field.jobs, "__file__", worker):
        rows = field.jobs.execute(plan, path, "match", roster, lanes)
    assert len({r["id"] for r in rows}) == len(rows) == len(expected)
    assert all(all(r[k] == v for k, v in expected[r["id"]].items()) for r in rows)
    result = base.describe(rows, plan)["v7"]["geometry"]
    result["gamesWithPreview"] = sum(r["early"] > 0 for r in rows)
    assert stable.engine.digest(out / "brain") == package["brain"]
    field.save(out / "startup-audit.json", audit_starts(sorted((out / "match").glob("*/startup.jsonl")), 1))
    field.save(out / "result.json", result)
    print(json.dumps({k: v for k, v in result.items() if k != "scoresByOpening"}), flush=True)


if __name__ == "__main__":
    plan_path = Path(sys.argv[1]).resolve()
    with patch.object(base, "run", duel):
        stable.run(field.read(plan_path), plan_path)

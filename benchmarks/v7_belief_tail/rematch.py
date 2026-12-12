"""Run the fresh paired rematch with the two binaries from the 200-game duel."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
import random
import shutil
import subprocess
import sys
import time
from pathlib import Path
from unittest.mock import patch

from head_to_head import ROOT, engine, field, play
from benchmarks.continual_search.startup_admission import audit as audit_starts


def ready(plan, dest):
    """Check UCI on this game's assigned CPUs before either player's clock begins."""
    checks = []
    for attempt in range(plan["readinessAttempts"]):
        start = time.monotonic()
        try:
            proc = subprocess.run([str(ROOT / plan["stockfish"])], input="uci\nisready\nquit\n",
                                  text=True, capture_output=True, timeout=5)
            ok = proc.returncode == 0 and {"uciok", "readyok"} <= set(proc.stdout.splitlines())
        except subprocess.TimeoutExpired:
            ok = False
        checks.append(dict(handshake=ok, seconds=time.monotonic() - start))
        field.save(dest / "readiness.json", checks)
        if ok and checks[-1]["seconds"] <= 1.5:
            return
        if attempt + 1 < plan["readinessAttempts"]:
            time.sleep(10)
    raise RuntimeError("Pre-game Stockfish readiness failed; fixture unplayed")


def summarize(plan, rows, roster):
    expected = {r["id"]: r for r in roster}
    assert len(rows) == len({r["id"] for r in rows}) == len(expected) == 400
    blocks = {}
    for row in rows:
        assert all(row[k] == v for k, v in expected[row["id"]].items())
        assert row["enabledUpdates"] or row["forfeit"]
        blocks.setdefault(row["seed"], {})[row["color"]] = row["points"]
    assert len(blocks) == 200 and all(set(block) == set(field.SIDES) for block in blocks.values())
    scores = [sum(block.values()) / 2 for _, block in sorted(blocks.items())]
    rng = random.Random(plan["bootstrapSeed"])
    shares = sorted(sum(rng.choices(scores, k=len(scores))) / len(scores) for _ in range(20000))
    points = sum(r["points"] for r in rows)
    forfeits = [dict(id=r["id"], side=r["forfeit"], reason=r["reason"]) for r in rows if r["forfeit"]]
    outcomes = Counter({key: sum(r["points"] == n for r in rows)
                        for key, n in (("W", 1), ("D", .5), ("L", 0))})
    return dict(games=len(rows), points=points, opponentPoints=len(rows) - points,
                wdl=dict(outcomes),
                pairedScore95=[shares[499], shares[19499]], forfeits=forfeits,
                activeGames=sum(r["enabledUpdates"] > 0 for r in rows),
                byColor={s: sum(r["points"] for r in rows if r["color"] == s) for s in field.SIDES})


def run(plan, path):
    for name, expected in (plan["hashes"] | plan["remoteHashes"]).items():
        assert engine.digest(ROOT / name) == expected, name
    out = ROOT / plan["output"]
    out.mkdir(exist_ok=False)
    field.save(out / "protocol.json", plan)
    previous = ROOT / plan["previousStudy"]
    receipt = field.read(previous / "build.json")
    shutil.copy2(previous / "brain", out / "brain")
    assert engine.digest(out / "brain") == receipt["brain"]
    field.save(out / "build.json", dict(sourceStudy=plan["previousStudy"], **receipt))
    allocation = field.bank.shared.hardware(plan["resources"], plan["resources"]["maximumWorkers"])
    lanes = field.bank.shared.bounded.LANES = allocation["lanes"]
    field.save(out / "allocation.json", allocation)

    def check_lane(i):
        dest = out / "isolation" / str(i)
        dest.mkdir(parents=True)
        command = [sys.executable, "-Bu", __file__, path, "--lane", dest]
        rc = field.bank.shared.bounded.run_logged(command, dest / "worker", i, timeout=120)
        assert rc["returncode"] == 0, i

    with ThreadPoolExecutor(max_workers=len(lanes)) as pool:
        list(pool.map(check_lane, range(len(lanes))))
    (out / "slots").mkdir()
    (out / "slots" / "0").touch()
    (out / "startup-failures").mkdir()
    for side in field.SIDES:
        dest = out / "parity" / side
        dest.mkdir(parents=True)
        spec = dict(stage="parity", white=side == "white", seed=plan["probeSeed"])
        field.save(dest / "result.json", field.jobs.probe(plan, dest, spec))
    roster = [r for r in field.fixture(plan, "match") if r["arm"] == "challenger"]
    assert len(roster) == 400 and len(set(tuple(r["opening"]) for r in roster)) == 200
    with patch.object(field.jobs, "__file__", __file__):
        rows = field.jobs.execute(plan, path, "match", roster, lanes)
    summary = summarize(plan, rows, roster)
    starts = audit_starts(sorted((out / "match").glob("*/startup.jsonl")), 1)
    field.save(out / "startup-audit.json", starts)
    assert engine.digest(out / "brain") == receipt["brain"]
    field.save(out / "result.json", summary)
    print(json.dumps(summary), flush=True)


if __name__ == "__main__":
    path = Path(sys.argv[1]).resolve()
    plan = field.read(path)
    limit = field.bank.shared.limited_bot
    with patch.object(field.bank.shared, "limited_bot", lambda parent, d, n, log: limit(parent, d, 1, log)):
        if len(sys.argv) == 2:
            with field.bank.compute_slot(plan["id"]):
                run(plan, path)
        elif sys.argv[2] == "--lane":
            with patch.object(field.prior.isolated_bank_study, "ObservedStops", field.prior.PatientStops):
                field.prior.isolated_bank_study.lane_contract(Path(sys.argv[3]))
        else:
            dest = Path(sys.argv[2])
            failures = ROOT / plan["output"] / "startup-failures"
            if len(list(failures.iterdir())) >= plan["startupFailureHold"]:
                raise RuntimeError("Admission held after repeated startup forfeits; fixture unplayed")
            ready(plan, dest)
            play(plan, dest)
            row = field.read(dest / "audited.json")
            if row["forfeit"] and (row["plies"] == 0 or "startup" in row["reason"].lower()):
                field.save(failures / (row["id"] + ".json"), row)

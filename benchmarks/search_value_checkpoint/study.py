"""Play a frozen composition, both parents, and release controls on fresh matched seeds."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys
import time
from unittest.mock import patch

if __name__ == "__main__":
    # Each lane owns its CPU pair. Child math libraries must not start a host-wide pool.
    os.environ.update(OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1", CUDA_VISIBLE_DEVICES="")

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.continual_search.resources import hardware
from benchmarks.continual_search.startup_admission import audit as startup_audit
from benchmarks.correction_returns.study import roster_pins
from benchmarks.guard_monotonic_games import run as parallel
from benchmarks.misty_issue_combination.parallel_remainder import schedule
from benchmarks.search_value_checkpoint.package import ARCHIVE, NAME, compose
from benchmarks.submission_composition.study import play, read, save, sha, unpack


def metrics(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def activation(rows, arm):
    assert rows and all(not row.get("error") for row in rows)
    expected_slip = arm in ("slip", "combined")
    expected_value = arm in ("value", "combined")
    counts = Counter()
    for row in rows:
        assert ("opponentSlip" in row) == expected_slip and ("learnedLeaves" in row) == expected_value
        if expected_slip:
            assert row["opponentSlip"]["uniformProbability"] == .125
            counts["slipVisits"] += row["opponentSlip"]["changedSetVisits"]
        if expected_value:
            counts["changedLeaves"] += row["learnedLeaves"]["changedChildren"]
        counts["emptyBelief"] += row["currentWorlds"] == 0
        counts["emergencies"] += row["source"] == "emergency"
        counts["decisions"] += 1
    return dict(counts)


def game(plan, index):
    import referee
    from benchmarks.misty_validation import contracts
    spec = plan["games"][index]
    arm = spec["arm"]
    out = ROOT / plan["output"]
    folder = out / arm / spec["id"] / "game"
    # Use the existing roster's bounded-Misty audit contract for the packaged release.
    working = dict(plan, output=str((out / arm).relative_to(ROOT)), rosterPlan=str(out / "roster.json"))
    normal_command = contracts.command_for
    normal_match = referee.run_match

    def command(root, opponent, manifest, seed, log):
        if not opponent.get("usePackagedRelease"):
            return normal_command(root, opponent, manifest, seed, log)
        return [str(ROOT / plan["python"]), "-I", "-S", "-B", str(out / "release/package/launch.py"),
                "--seed", str(seed), "--metrics", str(log)]

    def named_match(*args, **kwargs):
        kwargs[spec["color"] + "_name"] = plan["labels"][arm]
        return normal_match(*args, **kwargs)

    with patch.object(contracts, "command_for", command), patch.object(referee, "run_match", named_match):
        play(working, index)
    assert read(folder / "candidate.launch.json")["candidate"] == plan["labels"][arm]
    if spec["opponent"] == "frozen":
        opposite = "black" if spec["color"] == "white" else "white"
        assert read(folder / "opponent.launch.json")["candidate"] == plan["labels"]["release"]
        assert read(folder / "replay.json")[opposite] == plan["labels"]["release"]
        activation(metrics(folder / "opponent.jsonl"), "release")
    save(folder / "activation.json", activation(metrics(folder / "candidate.jsonl"), arm))


def screen(rows):
    cells = {}
    for row in rows:
        if row["stage"] == "population":
            key = (row["arm"], row["opponent"])
            g = cells.setdefault(key, {})
            ident = (row["seed"], row["color"])
            assert ident not in g
            g[ident] = row["score"]
    assert len(cells) == 7
    for cell in cells.values():
        assert len(cell) == 24 and len({s for s,c in cell}) == 12
        assert all((s,"white") in cell and (s,"black") in cell for s,c in cell)
    by = {f"{a}/{b}":sum(g.values()) for (a,b),g in cells.items()}
    others = ("auxiliary", "misty-opening")
    assert all(cells["release", op].keys() == cells["combined", op].keys() for op in others)
    assert all(cells[a, "frozen"].keys() == cells["combined", "frozen"].keys() for a in ("slip","value"))
    passes = (by["combined/frozen"] >= 15 and all(by["combined/"+op] >= 12 for op in others)
              and sum(by["combined/"+op] for op in others) >= sum(by["release/"+op] for op in others))
    return dict(pointsOutOf24=by, eligibleForConfirmation=passes)


def run_study(plan, path):
    from benchmarks.persistent_opponent.package_repair import wire
    out = ROOT / plan["output"]
    with compute_slot(plan["id"]) as fd:
        out.mkdir(exist_ok=False)
        save(out / "protocol.json", plan)
        stages = {}
        def status(which):
            tmp = out / "progress.tmp"
            tmp.write_text(json.dumps(dict(status=which, checkedAt=datetime.now(timezone.utc).isoformat(), stages=stages)))
            tmp.replace(out / "progress.json")
        try:
            status("qualifying Linux archive")
            pins = {**roster_pins(plan), **plan["hashes"], **plan["remoteHashes"]}
            def verify():
                for filename, expected in pins.items():
                    assert sha(ROOT / filename) == expected, filename
            verify()
            paths = {k: ROOT/v for k,v in plan["archives"].items()}
            receipt = compose(paths, out / ARCHIVE)
            assert receipt["manifest"] == plan["expectedManifest"]
            paths["combined"] = out / ARCHIVE
            for arm, archive in paths.items():
                base = out / arm
                base.mkdir()
                manifest = unpack(archive, base / "package", sha(archive))
                for key,item in manifest["files"].items():
                    pins[str((base / "package" / key).relative_to(ROOT))] = item["sha256"]
                pins[str((base / "package/package-manifest.json").relative_to(ROOT))] = sha(base / "package/package-manifest.json")
            pins[str((out / ARCHIVE).relative_to(ROOT))] = receipt["sha256"]
            save(out / "pins.json", pins)
            log = out / "wire.jsonl"
            exercised = wire(ROOT / plan["python"], out / "combined/package", log, plan["wireSeed"])
            counts = activation(metrics(log), "combined")
            assert counts["slipVisits"] > 0 and counts["changedLeaves"] > 0
            assert read(log.with_suffix(".launch.json"))["candidate"] == NAME
            save(out / "qualification.json", dict(package=receipt, live=exercised, activation=counts))
            roster = read(ROOT / plan["rosterPlan"])
            roster["bots"]["frozen"] = dict(roster["bots"]["candidate"], usePackagedRelease=True, label=plan["labels"]["release"])
            save(out / "roster.json", roster)
            hw = hardware(plan["resources"], plan["resources"]["maximumWorkers"])
            lanes = parallel.LANES = hw["lanes"]
            save(out / "hardware.json", hw)
            os.sched_setaffinity(0, {cpu for lane in lanes for cpu in lane})
            slots = out / "startup-slots"
            slots.mkdir()
            for i in range(plan["resources"]["startupSlots"]):
                (slots / str(i)).touch()
            for arm in paths:
                (out / arm / "startup-slots").symlink_to(slots, target_is_directory=True)
            started = time.monotonic()
            rows = []
            def run(index, lane):
                g = plan["games"][index]
                d = out / g["arm"] / g["id"]
                assert time.monotonic()-started < plan["wallSeconds"]-plan["maxGameSeconds"]
                cmd = [ROOT / plan["python"], "-B", Path(__file__).resolve(), "--plan", path, "--game", str(index)]
                proc = parallel.run_logged(cmd, d, lane, timeout=plan["maxGameSeconds"], slot_fd=fd)
                summary = d / "game/summary.json"
                row = read(summary) if summary.exists() else None
                return dict(index=index, game=row, ok=bool(row and not row["failure"] and proc["returncode"]==0
                                                           and (d / "game/activation.json").is_file()))
            def publish(result):
                with (out / "attempts.jsonl").open("a") as f:
                    f.write(json.dumps(result)+"\n")
                g = plan["games"][result.get("index",result.get("spec"))]
                key = "/".join([g["stage"],g["arm"],g["opponent"]])
                cell = stages.setdefault(key, dict(games=0,points=0.,failures=0))
                summary = result.get("game")
                cell["games"] += int(summary is not None)
                cell["points"] += (summary or {}).get("score") or 0.
                cell["failures"] += int(not result["ok"])
                status("playing "+g["stage"])
            for stage in ("safety","population"):
                indices = [i for i,g in enumerate(plan["games"]) if g["stage"]==stage]
                batch = schedule(indices,lanes[:len(indices)],run,publish)
                assert len(batch)==len(indices) and all(r["ok"] for r in batch), "Game failure: inspect preserved attempts"
                rows.extend(r["game"] for r in batch)
            audit = startup_audit(sorted(out.glob("*/*/game/startup-admission.jsonl")),plan["resources"]["startupSlots"])
            assert audit["initializations"] == 2*len(rows)
            verify()
            save(out / "startup-audit.json",audit)
            save(out / "review.json", dict(**screen(rows), games=len(rows), failures=0, archive=receipt["sha256"]))
            status("completed")
        except BaseException as error:
            save(out / "failure.json", dict(error=repr(error)))
            status("stopped for review")
            raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--game", type=int)
    args = parser.parse_args()
    plan = read(args.plan)
    if args.game is None:
        run_study(plan, args.plan.resolve())
    else:
        game(plan, args.game)

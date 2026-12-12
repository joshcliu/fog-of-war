"""Run the frozen sighting match with isolated live logs and verified per-game publication."""
import errno
import hashlib
import json
import os
from pathlib import Path
import random
import shutil
import sys
import tempfile
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.v8_wide_white_sighting import study

field = study.field


def enough_space(directory, minimum):
    usage = os.statvfs(directory)
    return usage.f_bavail * usage.f_frsize >= minimum and usage.f_favail >= 4096


def wait_for_space(directory, minimum):
    while not enough_space(directory, minimum):
        time.sleep(10)


def file_hash(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def manifest(directory):
    return {str(p.relative_to(directory)): file_hash(p) for p in directory.rglob("*") if p.is_file()}


def publish_game(source, destination, minimum):
    # The worker has exited. Never rerun it to recover from a publication failure.
    expected = manifest(source)
    staging = destination.with_name("." + destination.name + ".publishing")
    if destination.exists() or staging.exists():
        raise FileExistsError(destination)
    while True:
        wait_for_space(destination.parent, minimum)
        try:
            shutil.copytree(source, staging, dirs_exist_ok=True, copy_function=shutil.copyfile)
            archived = manifest(staging)
            archived.pop("archive-sha256.json", None)
            if expected != archived:
                raise ValueError("Game archive differs from the worker output")
            (staging / "archive-sha256.json").write_text(json.dumps(expected, sort_keys=True) + "\n")
            staging.rename(destination)
            break
        except (OSError, shutil.Error) as exc:
            # copytree can aggregate per-file OSErrors into a shutil.Error.
            if exc.errno not in (errno.ENOSPC, errno.EDQUOT) and not any(
                marker in str(exc) for marker in ("[Errno 28]", "[Errno 122]")
            ):
                raise
            time.sleep(10)
    shutil.rmtree(source)  # Only this worker's verified, privately staged copy.


def frozen_build(plan, out):
    archive = ROOT / plan["frozenSightingStudy"]
    for name in ("brain", "brain-sighting", "color-brain", "sighting-player"):
        shutil.copy2(archive / name, out / name)
        assert file_hash(out / name) == plan["remoteHashes"][str((archive / name).relative_to(ROOT))]
    return field.read(archive / "build.json")


def execute(plan, path, stage, specs, lanes):
    out = ROOT / plan["output"]
    games = out / stage
    games.mkdir()
    min_free = plan["storage"]["minimumDurableMiB"] * 1024 ** 2
    scratch = Path(tempfile.mkdtemp(prefix=plan["id"] + "-", dir="/dev/shm"))
    assert scratch.stat().st_dev != games.stat().st_dev
    random.Random(plan["probeSeed"]).shuffle(specs)
    field.save(out / (stage + "-roster.json"), specs)
    field.save(out / "storage.json", dict(live=str(scratch), destination=str(games),
               temporaryDevice=scratch.stat().st_dev, durableDevice=games.stat().st_dev,
               minimumDurableBytes=min_free, verifiedPublication=True))
    durable_ledger = out / (stage + "-closed.jsonl")
    # Each durable ledger write is an atomic replace from this single collector.
    # Short writes or ENOSPC cannot leave a partial record in the live ledger.
    closed = []

    def persist(record):
        closed.append(json.dumps(record) + "\n")
        temporary = durable_ledger.with_suffix(".tmp")
        while True:
            wait_for_space(out, min_free)
            try:
                temporary.write_text("".join(closed))
                temporary.replace(durable_ledger)
                return
            except OSError as exc:
                if exc.errno not in (errno.ENOSPC, errno.EDQUOT):
                    raise
                time.sleep(10)

    def play(spec, lane):
        wait_for_space(games, min_free)
        wait_for_space(scratch, plan["storage"]["minimumTemporaryMiB"] * 1024 ** 2)
        live = scratch / spec["id"]
        live.mkdir()
        field.save(live / "spec.json", spec)
        target = games / spec["id"]
        try:
            rc = field.bank.shared.bounded.run_logged(
                [sys.executable, "-Bu", __file__, path, live], live / "worker", lane, timeout=3600)
            if rc["returncode"]:
                raise RuntimeError(spec["id"] + " " + (live / "worker/stderr.txt").read_text()[-1600:])
            row = field.read(live / "audited.json")
            assert "sighting" in row and all(row[k] == v for k, v in spec.items())
        finally:
            publish_game(live, target, min_free)
        return dict(ok=True, row=row)

    records = field.jobs.shared.schedule(specs, lanes, play, persist)
    errors = [item for item in records if not item["ok"]]
    if len(records) != len(specs) or errors:
        field.save(out / "result.json", dict(status="execution failure", stage=stage,
                   returned=len(records), errors=errors))
        raise RuntimeError("Stopped after worker failure; archived evidence retained")
    scratch.rmdir()
    return [item["row"] for item in records]


def main():
    path = Path(sys.argv[1]).resolve()
    plan = field.read(path)
    limited = field.bank.shared.limited_bot
    with patch.object(field.bank.shared, "limited_bot", lambda bot, d, n, log: limited(bot, d, 1, log)):
        if len(sys.argv) == 2:
            with (field.bank.compute_slot(plan["id"]), patch.object(field.jobs, "execute", execute),
                  patch.object(field.jobs, "probe", study.probe),
                  patch.multiple(study.grid, build=frozen_build, roster=study.roster,
                                 summarize=study.summarize, __file__=__file__)):
                wait_for_space(ROOT / "results", plan["storage"]["minimumDurableMiB"] * 1024 ** 2)
                study.grid.run(plan, path)
        elif sys.argv[2] == "--lane":
            with patch.object(field.prior.isolated_bank_study, "ObservedStops", field.prior.PatientStops):
                field.prior.isolated_bank_study.lane_contract(Path(sys.argv[3]))
        else:
            if len(list((ROOT / plan["output"] / "startup-failures").iterdir())) >= plan["startupFailureHold"]:
                raise RuntimeError("Repeated startup failures; hold admissions")
            study.play(plan, Path(sys.argv[2]))


if __name__ == "__main__":
    main()

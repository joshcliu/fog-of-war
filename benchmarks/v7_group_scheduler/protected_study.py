"""Run fixed scheduler comparisons with one cold start and eight concurrent games."""
from contextlib import ExitStack
import shutil
import sys
from pathlib import Path
from unittest.mock import patch

import study as base
import stream_study as streaming
from build import ROOT, engine, field


def frozen_diagnostic(plan, out, lanes):
    prior = ROOT / plan["previousStudy"]
    for name in ("model.hpp", "model.json", "diagnostic.json"):
        shutil.copyfile(prior / name, out / name)
    return (out / "model.hpp").read_text(), field.read(out / "diagnostic.json")["eligible"]


def frozen_build(plan, out, code):
    prior = ROOT / plan["previousStudy"]
    receipt = field.read(prior / "build.json")
    assert code == (prior / "model.hpp").read_text()
    shutil.copytree(prior / "sources", out / "sources")
    shutil.copy2(prior / "brain", out / "brain")
    assert engine.digest(out / "brain") == receipt["brain"]
    for name, expected in receipt["sources"].items():
        assert engine.digest(out / "sources" / name) == expected
    return receipt


def protected_run(plan, path):
    assert plan["resources"]["maximumWorkers"] == 8 and plan["startupSlots"] == 1
    original_schedule = field.jobs.shared.schedule
    original_package = base.package
    frozen = plan["implementation"] == "frozen-preview"

    def schedule(specs, lanes, play, publish):
        def audited(spec, lane):
            result = play(spec, lane)
            row = result["row"]
            if row["forfeit"] and (row["plies"] == 0 or "startup" in row["reason"].lower()):
                return dict(result, ok=False, error="Startup failed; stop admission and preserve all active games")
            return result
        return original_schedule(specs, lanes, audited, publish)

    def package(parent, out, mode):
        receipt = original_package(parent, out, mode)
        if frozen:
            previous = field.read(ROOT / plan["previousStudy"] / "packages.json")
            assert receipt["sha256"] == previous[mode]["sha256"]
        return receipt

    with ExitStack() as stack:
        stack.enter_context(field.bank.compute_slot(plan["id"]))
        stack.enter_context(patch.object(field.jobs.shared, "schedule", schedule))
        stack.enter_context(patch.object(base, "package", package))
        stack.enter_context(patch.object(base, "__file__", str(Path(__file__).resolve())))
        if frozen:
            stack.enter_context(patch.object(base, "build", lambda out, weights: frozen_build(plan, out, weights)))
            stack.enter_context(patch.object(base, "replays", frozen_diagnostic))
        else:
            assert plan["implementation"] == "streaming-preview"
            stack.enter_context(patch.object(base, "build", streaming.build))
            stack.enter_context(patch.object(base, "replays", streaming.replays))
        base.run(plan, path)


if __name__ == "__main__":
    path = Path(sys.argv[1]).resolve()
    plan = field.read(path)
    if len(sys.argv) == 2:
        protected_run(plan, path)
    elif sys.argv[2] == "--lane":
        with patch.object(field.prior.isolated_bank_study, "ObservedStops", field.prior.PatientStops):
            field.prior.isolated_bank_study.lane_contract(Path(sys.argv[3]))
    else:
        original = field.bank.shared.limited_bot
        def serial_start(parent, directory, count, log):
            return original(parent, directory, plan["startupSlots"], log)
        with patch.object(field.bank.shared, "limited_bot", serial_start):
            base.play(plan, Path(sys.argv[2]))

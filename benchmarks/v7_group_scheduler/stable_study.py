"""Qualify lane readiness before an unplayed game, with unchanged match clocks."""
import json
import subprocess
import sys
import threading
import time
from pathlib import Path
from unittest.mock import patch

from protected_study import base, field, frozen_build, frozen_diagnostic
from build import ROOT, engine
from benchmarks.host_admission import HostAdmission


def run(plan, path):
    out = ROOT / plan["output"]
    shared = field.jobs.shared
    schedule_games = shared.schedule
    slot = threading.Lock()
    original_package = base.package
    cancellation = threading.Event()
    clock = time.monotonic
    admission = plan["hostAdmission"]

    def schedule(specs, lanes, play, publish):
        def ready_game(spec, lane):
            dest = out / "readiness" / spec["stage"] / spec["id"]
            obs = HostAdmission(admission, lanes[lane], dest)
            stop = clock() + admission["maximumWaitPerGateSeconds"]
            probe = ["taskset", "-c", ",".join(map(str, lanes[lane])), str(ROOT / plan["stockfish"])]
            for attempt in range(1, admission["maximumProbes"] + 1):
                if cancellation.is_set():
                    return dict(ok=False, admitted=False, spec=spec, error="Earlier infrastructure hold")
                if clock() >= stop:
                    break
                obs.wait("host-" + str(attempt))
                with slot:
                    began = clock()
                    try:
                        uci = subprocess.run(probe, input="uci\nsetoption name Threads value 1\nsetoption name Hash value 16\nucinewgame\nisready\nquit\n",
                                             capture_output=True, text=True, timeout=admission["probeTimeoutSeconds"])
                        ok = uci.returncode == 0 and {"uciok", "readyok", "id name Stockfish 14"} <= set(uci.stdout.splitlines())
                    except subprocess.TimeoutExpired:
                        ok = False
                    seconds = clock() - began
                engine.save(dest / ("uci-" + str(attempt) + ".json"), dict(ok=ok, seconds=seconds, cpus=lanes[lane]))
                if ok and seconds <= admission["maximumProbeSeconds"]:
                    if cancellation.is_set():
                        return dict(ok=False, admitted=False, spec=spec, error="Earlier infrastructure hold")
                    result = play(spec, lane)
                    row = result["row"]
                    if row["forfeit"] and (row["plies"] == 0 or "startup" in row["reason"].lower()):
                        cancellation.set()
                        return dict(result, ok=False, admitted=True, error="Unmodified bot startup failed; stop")
                    return result
                time.sleep(admission["probeBackoffSeconds"])
            cancellation.set()
            return dict(ok=False, admitted=False, spec=spec, error="Unplayed fixture: lane failed readiness")
        def checked(spec, lane):
            try:
                return ready_game(spec, lane)
            except Exception:
                cancellation.set()
                raise
        return schedule_games(specs, lanes, checked, publish)

    def archive(parent, folder, mode):
        info = original_package(parent, folder, mode)
        expected = field.read(ROOT / plan["previousStudy"] / "packages.json")[mode]
        assert info["sha256"] == expected["sha256"]
        return info

    assert plan["resources"]["maximumWorkers"] == 4 and plan["startupSlots"] == 1
    with field.bank.compute_slot(plan["id"]), patch.object(shared, "schedule", schedule), \
            patch.object(base, "__file__", str(Path(__file__).resolve())), patch.object(base, "replays", frozen_diagnostic), \
            patch.object(base, "build", lambda d, c: frozen_build(plan, d, c)), patch.object(base, "package", archive):
        base.run(plan, path)


if __name__ == "__main__":
    path = Path(sys.argv[1]).resolve()
    plan = field.read(path)
    if len(sys.argv) == 2:
        run(plan, path)
    elif sys.argv[2] == "--lane":
        with patch.object(field.prior.isolated_bank_study, "ObservedStops", field.prior.PatientStops):
            field.prior.isolated_bank_study.lane_contract(Path(sys.argv[3]))
    else:
        limit = field.bank.shared.limited_bot
        with patch.object(field.bank.shared, "limited_bot", lambda parent, d, n, log: limit(parent, d, 1, log)):
            base.play(plan, Path(sys.argv[2]))

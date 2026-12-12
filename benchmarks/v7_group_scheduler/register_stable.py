"""Register the final infrastructure comparison before testing new openings."""
import json
from unittest.mock import patch
import register_protected as previous

ID = "sketch5-v7-group-scheduler-readiness-2026-11-23-v1"
path = previous.PLANS / (ID + ".json")


def main():
    p = previous.read(previous.PLANS / (previous.PROTECTED + ".json"))
    p.update(id=ID, output="results/" + ID, amends=previous.PROTECTED)
    p["resources"]["maximumWorkers"] = 4
    p["hostAdmission"] = dict(maximumWaitPerGateSeconds=1200, maximumTotalWaitSeconds=1200,
        sampleSeconds=2, consecutiveSamples=2, maximumLoadPerLogicalCPU=1.0, maximumCpuPressureAvg10=35,
        maximumMemoryFullAvg10=2, minimumPinnedIdleFraction=.25, maximumProbes=6, probeTimeoutSeconds=5,
        maximumProbeSeconds=1.5, probeBackoffSeconds=30)
    p["admission"] = ("After the single-startup run recorded a 10.35-second Stockfish failure in frozen v7, "
        "measure host pressure and actual pinned Stockfish handshake before each fixture. Four lanes, one bot start. "
        "Handshakes contain no chess positions, moves or candidate evaluations. Waiting is outside both game clocks. "
        "A readiness failure does not enter game scoring and stops the run after its bounded wait. "
        "Any actual startup forfeit is counted, stops admissions, and closes this overnight comparison without additional resets. "
        "Never replay a prior fixture. Scientific model, packages, clocks, stages and qualification remain fixed.")
    with patch.object(previous, "PROTECTED", ID):
        lines = previous.new_openings()
    for stage, n in previous.STAGES.items():
        p[stage + "Openings"] = [next(lines) for _ in range(n)]
        p[stage + "Seed"] += 18000000
    p["probeSeed"] += 18000000
    p["bootstrapSeed"] += 18000000
    for f in [previous.HERE / "register_stable.py", previous.HERE / "stable_study.py", previous.ROOT / "benchmarks/host_admission.py"]:
        p["hashes"][str(f.relative_to(previous.ROOT))] = previous.engine.digest(f)
    text = json.dumps(p, indent=2) + "\n"
    if path.exists():
        assert path.read_text() == text
    else:
        path.write_text(text)


if __name__ == "__main__":
    main()

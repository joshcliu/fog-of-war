"""Check admission of expired packets and later ordered catch-up with real V6 binaries."""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.v5_deadline_reserve.player import Worker, wire
from benchmarks.v6_phase_clock.contracts import args_for, history
from benchmarks.v6_live_forks.controller import replace


BASE = ROOT / "results/local-v6-native-two-core-handoff-2026-11-21-v2"
OUT = ROOT / "results/local-v6-helper-queue-2026-11-21-v1"
SOURCE = Path(__file__).with_name("queued_helper.hpp")
ENGINE = ROOT / "reference/assets/stockfish14"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build():
    sources = OUT / "sources"
    shutil.copytree(BASE / "sources", sources)
    shutil.copy(SOURCE, sources)
    preview = sources / "preview.hpp"
    code = replace(preview.read_text(), "Answer play(const Packet& packet, double started)",
                   "Answer play(const Packet& packet, double started, double stop=INFINITY, bool current=true)")
    code = replace(code, "started + packet.bank - std::min(2.,packet.bank*.25) - .05;",
                   "std::min(stop, started + packet.bank - std::min(2.,packet.bank*.25) - .05);")
    code = replace(code, "if (backfill && exhausted) {", "if (current && backfill && exhausted) {")
    code = replace(code, "if (!exhausted && now()<deadline) {", "if (current && !exhausted && now()<deadline) {")
    preview.write_text(code)
    brain = sources / "brain.cpp"
    code = replace(brain.read_text(), '#include "native_handoff.hpp"', '#include "native_handoff.hpp"\n#include "queued_helper.hpp"')
    code = replace(code, 'if (role=="helper")', 'if (role=="queued-helper") return run_queued_helper(side,std::stoull(argv[3]),argv[4]);\n        if (role=="helper")')
    brain.write_text(code)
    subprocess.run(["c++", "-O3", "-std=c++17", "-pthread", str(brain), "-o", str(OUT / "brain")], check=True)


def exercise(side, queued):
    binary = OUT / "brain" if queued else BASE / "brain"
    worker = Worker(args_for(binary, ENGINE), "queued-helper" if queued else "helper", "w" if side else "b")
    transcript = []
    records = []
    try:
        for seq, (actual, views, legal) in enumerate(history(side), 1):
            if seq > 4:
                break
            if actual != "-":
                transcript.append("a:" + actual)
            transcript.extend("o:" + v for v in views)
            expired = seq in (2, 3)
            start = time.monotonic()
            worker.send(wire(seq, actual, "-", 25, start + (-1 if expired else 5), views))
            row = worker.read(start + 8)
            assert row is not None and row["seq"] == seq
            elapsed = time.monotonic() - start
            if queued and expired:
                assert row["pending"] == seq - 1 and row["applied"] == 0
                assert not row["choice"] and not row["searchedRoots"]
                assert row["consumed"] == records[0]["consumed"]
            else:
                assert row["consumed"] == transcript
                if seq > 1:
                    assert row["choice"] in legal and row["searchedRoots"] > 0
                if queued:
                    assert row["pending"] == 0 and row["applied"] == (3 if seq == 4 else 1)
            records.append(dict(seq=seq, expired=expired, choice=row["choice"], roots=row["searchedRoots"],
                                consumed=row["consumed"], applied=row.get("applied"), elapsed=elapsed))
    finally:
        worker.close()
    return records


def run():
    OUT.mkdir(exist_ok=False)
    assert digest(BASE / "brain") == json.loads((BASE / "summary.json").read_bytes())["binarySha256"]
    build()
    os.environ["FOW_BOOKMARK"] = "1"
    cases = {name: {mode: exercise(side, mode == "queued") for mode in ("original", "queued")}
             for name, side in (("white", True), ("black", False))}
    pins = {str(p.relative_to(ROOT)): digest(p) for p in [SOURCE, Path(__file__).resolve(), BASE / "brain",
            ENGINE, OUT / "brain", ROOT / "benchmarks/v5_deadline_reserve/player.py",
            *sorted((BASE / "sources").glob("*")), *sorted((OUT / "sources").glob("*"))] if p.is_file()}
    with (OUT / "summary.json").open("x") as f:
        json.dump({"cases": cases, "pins": pins, "scope": "real binaries, controlled opening deadlines, zero games"}, f, indent=2)
        f.write("\n")


if __name__ == "__main__":
    with compute_slot("Absolute deadline and queued private observations for the two-core helper"):
        run()


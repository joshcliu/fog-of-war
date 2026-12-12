"""Measure fresh-root reply coverage on saved private prefixes from the width screen."""
import gzip
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.v5_deadline_reserve.player import wire

SCREEN = ROOT / "results/sketch5-v7-fresh-root-grid-2026-11-23-v1"
MODEL = ROOT / "results/sketch5-v6-tactical-sampler-games-2026-11-21-v1/model"
ENGINE = ROOT / "results/arena-openings-v1/reference/assets/stockfish14"


def read(path):
    return json.loads(path.read_bytes())


def checksum(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build(out):
    src = out / "sources"
    shutil.copytree(SCREEN / "sources", src)
    search = src / "search.hpp"
    assert checksum(search) == read(SCREEN / "build.json")["search"]
    text = search.read_text()
    anchor = '        m.set("mixedActions",'
    assert text.count(anchor) == 1
    search.write_text(text.replace(anchor, (HERE / "depth_metrics.inc").read_text() + anchor))
    binary = out / "brain"
    subprocess.run(["c++", "-std=c++17", "-O3", "-pthread", src/"brain.cpp", "-o", binary], check=True)
    return binary


def cases():
    # Select by sampler activation on the first unforced turn, blind to results.
    for folder in sorted((SCREEN / "match").glob("*-fresh128-*")):
        side = read(folder / "spec.json")["color"]
        with gzip.open(folder / (side + ".jsonl.gz"), "rt") as f:
            turn = next(t for t in map(json.loads, f) if t["decisionSource"] != "prefix")
        if turn.get("freshWorlds") == 128:
            yield folder


def probe(binary, folder, rounds, enabled):
    spec = read(folder / "spec.json")
    with gzip.open(folder / "replay.json.gz", "rt") as f:
        frames = json.load(f)["frames"]
    env = dict(os.environ, FOGITOS_FRESH_FLOOR="128", FOGITOS_EXACT_BELIEF="1",
               FOGITOS_FRESH_DEPTH_AUDIT=str(int(enabled)), FOW_TACTICAL32="tactical",
               FOW_PRIOR_MODEL=str(MODEL), FOW_PRIOR_PYTHON=str(ROOT/".venv/bin/python"),
               FOW_PRIOR_SCRIPT=str(ROOT/"benchmarks/v6_tactical_sampler/server.py"),
               OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1")
    packets = []
    side = spec["color"]
    offset = int(side == "black")
    for ply in range(offset, offset+5, 2):
        views = [f[side] for f in frames[max(0,ply-1):ply+1]]
        bank = frames[ply]["clocks"][offset]
        forced = spec["opening"][ply] if ply < 4 else "-"
        packets.append((1+ply//2, forced, bank, views))
    with subprocess.Popen([binary, "candidate", side[0], str(spec[side+"Seed"]), ENGINE, str(rounds)],
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=env) as proc:
        assert proc.stdout.readline().strip() == b"READY"
        for seq, forced, bank, views in packets:
            proc.stdin.write(wire(seq, "-", forced, bank, time.monotonic()+bank-2, views))
            proc.stdin.flush()
            row = json.loads(proc.stdout.readline())
            if forced != "-":
                assert row["choice"] == forced
        proc.stdin.close()
        assert proc.wait(timeout=10) == 0
    keys = ["choice", "strategy", "iterations", "expansions", "positions", "freshWorlds",
            "rootWorlds", "samplerExpired"]
    if enabled:
        keys += ["expandedFreshRoots", "freshRootsWithReply", "freshRootsWithChosenReply",
                 "expandedFreshReplyNodes", "freshDepthAuditSeconds"]
        assert 0 <= row["freshRootsWithChosenReply"] <= row["freshRootsWithReply"] <= row["expandedFreshRoots"] <= row["freshWorlds"]
        assert row["freshRootsWithReply"] <= row["expandedFreshReplyNodes"]
        assert row["expandedFreshRoots"] + row["expandedFreshReplyNodes"] <= row["expansions"]
    return {k: row[k] for k in keys}


def main():
    report = {"stage": "local private-history mechanics only", "source": SCREEN.name, "cases": []}
    with tempfile.TemporaryDirectory() as tmp, compute_slot("fresh-root depth accounting"):
        binary = build(Path(tmp))
        report["binarySha256"] = checksum(binary)
        for folder in list(cases())[:3]:
            plain = probe(binary, folder, 24, False)
            fixed = probe(binary, folder, 24, True)
            assert all(fixed[k] == v for k, v in plain.items())
            row = probe(binary, folder, 0, True)
            report["cases"].append(dict(id=folder.name, fixed24=fixed, ordinaryClock=row))
    assert report["cases"], "No eligible source prefixes"
    print(json.dumps(report, indent=2))
    if len(sys.argv) == 2:
        with Path(sys.argv[1]).open("x") as f:
            json.dump(report, f, indent=2)
            f.write("\n")


if __name__ == "__main__":
    main()

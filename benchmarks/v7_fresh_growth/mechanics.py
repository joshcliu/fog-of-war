"""Test clock admission and extra worker publications on three archived private decisions."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from benchmarks.v5_deadline_reserve.player import wire
from benchmarks.v7_fresh_growth.build import HERE, ROOT, MODE, build


def play(binary, engine, python, fixture, mode, bank, rounds):
    env = dict(os.environ, FOGITOS_FRESH_FLOOR="128", FOGITOS_EXACT_BELIEF="1",
               FOGITOS_FRESH_DEPTH_AUDIT="1", FOW_TACTICAL32="tactical",
               FOW_PRIOR_MODEL=str(ROOT/"results/sketch5-v6-tactical-sampler-games-2026-11-21-v1/model"),
               FOW_PRIOR_SCRIPT=str(ROOT/"benchmarks/v6_tactical_sampler/server.py"),
               FOW_PRIOR_PYTHON=str(python), OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1")
    env[MODE] = mode
    with subprocess.Popen([binary,"candidate",fixture["side"],str(fixture["seed"]),engine,str(rounds)],
                          env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        assert proc.stdout.readline().strip() == b"READY"
        for seq, turn in enumerate(fixture["turns"], 1):
            forced = turn["forced"]
            remaining = 180 if forced != "-" else bank
            proc.stdin.write(wire(seq,"-",forced,remaining,time.monotonic()+remaining-2,turn["views"]))
            proc.stdin.flush()
            raw = json.loads(proc.stdout.readline())
            assert raw["growthMode"] == mode and raw["combinedBelief"] and raw["freshFloor"] == 128
            if forced != "-":
                assert raw["choice"] == forced and raw["growthGrant"] == raw["growthNodes"] == 0
        proc.stdin.close()
        assert proc.wait(timeout=10) == 0
    assert raw["choice"] in raw["strategy"]
    return {k:raw[k] for k in ("choice","strategy","growthGrant","growthNodes","expansions","iterations",
                              "freshWorlds","freshRootsWithReply","freshRootsWithChosenReply","searchSeconds")}


def check(binary, engine, python):
    fixtures = json.loads((HERE/"private.json").read_text())
    receipts = []
    modes = ["ordinary","refine","joint"]
    for index, fixture in enumerate(fixtures):
        runs = {}
        # Rotate the order used on consecutive fixtures.
        for mode in modes[index:] + modes[:index]:
            row = play(binary, engine, python, fixture, mode, 180, 0)
            assert row["growthGrant"] == int(mode != "ordinary")
            assert (row["growthNodes"] > 0) == (mode == "joint")
            runs[mode] = row
        assert len({r["freshWorlds"] for r in runs.values()}) == 1
        receipts.append(dict(source=fixture["source"], runs=runs))
    fixed = [play(binary,engine,python,fixtures[1],mode,180,24) for mode in modes]
    for row in fixed:
        assert row["growthGrant"] == row["growthNodes"] == 0
        assert all(row[k] == fixed[0][k] for k in row if k != "searchSeconds")
    low = play(binary,engine,python,fixtures[1],"joint",18,0)
    tapered = play(binary,engine,python,fixtures[1],"joint",32,0)
    assert low["growthGrant"] == low["growthNodes"] == 0
    assert 0 < tapered["growthGrant"] < 1 and tapered["growthNodes"] > 0
    return dict(cases=receipts, fixed=fixed, low=low, tapered=tapered)


if __name__ == "__main__":
    from benchmarks.compute_slot import compute_slot
    import tempfile
    with tempfile.TemporaryDirectory() as tmp, compute_slot("local fresh 128 joint-search preflight"):
        out = Path(tmp)
        receipt = build(out)
        check_result = check(out/"brain", ROOT/"results/arena-openings-v1/reference/assets/stockfish14",ROOT/".venv/bin/python")
    with Path(sys.argv[1]).open("x") as f:
        json.dump(dict(build=receipt,mechanics=check_result),f,indent=2)
        f.write("\n")

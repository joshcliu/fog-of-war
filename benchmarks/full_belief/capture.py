"""Replay v5's private FIFO operations with its frozen Linux binary and seal whole pools."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import gzip
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]


def capture(package, private_path, out):
    sys.path[:0] = [str(package), str(package / "correctness/native"), str(package / "correctness/source/src"),
                    str(package / "runtime/site-packages"), str(package / "vendor/mit-starter")]
    import chess
    import fow_rust
    from benchmarks.misty_bridge.adapter import PrivateHistory
    from benchmarks.misty_deadline_contract.adapter import LedgerEnumerator
    assert Path(fow_rust.__file__).resolve().is_relative_to(package)
    private = json.loads(private_path.read_text())
    assert set(private) == {"side", "seed", "views", "own", "turns", "anchors"}
    side = private["side"] == "white"
    history = PrivateHistory(side)
    ledger = LedgerEnumerator(side, private["seed"])
    diverged = []
    summary = []
    for turn in private["turns"]:
        ply = turn["ply"]
        while history.ply < ply:
            index = history.ply + 1
            view = history.accept(private["views"][index])
            if index:
                action = private["own"].get(str(index - 1))
                assert (action is not None) == ((index % 2 == 1) == side)
                ledger.append(chess.Move.from_uci(action) if action else None, view)
        assert ledger.digest == turn["digest"]
        for count in turn["steps"]:
            if count and ledger.native.advance(1., count) != count:
                if ply not in diverged:
                    diverged.append(ply)
        state = list(ledger.native.stats())
        if state != turn["stats"] and ply not in diverged:
            diverged.append(ply)
        if ply not in private["anchors"]:
            continue
        worlds = ledger.native.get_by_index(list(range(ledger.size)))
        assert len(worlds) == len(set(worlds)) == state[1]
        roots = turn["roots"]
        missing = len(set(roots).difference(worlds))
        pool_path = out / f"pool-{ply}.fen.gz"
        with gzip.open(pool_path, "xt", compresslevel=1) as dest:
            dest.writelines(fen + "\n" for fen in worlds)
        summary.append(dict(ply=ply, size=len(worlds), liveSize=turn["stats"][1], traceCoverage=turn["coverage"],
                            supportedLiveDraw=len(roots)-missing, liveDraw=len(roots), missingLoggedFens=missing,
                            matchesRecordedWork=not diverged and missing == 0, divergentPlies=list(diverged),
                            view=private["views"][ply], moves=sorted(m.uci() for m in history.legal_moves()),
                            pool=pool_path.name, sha256=hashlib.sha256(pool_path.read_bytes()).hexdigest()))
    with (out / "capture.json").open("x") as dest:
        json.dump(summary, dest)


def run(path):
    sys.path.insert(0, str(ROOT))
    from benchmarks.compute_slot import compute_slot
    from benchmarks.continual_search.resources import hardware
    from benchmarks.submission_composition.study import read, save, sha, unpack
    plan = read(path)
    out = ROOT / plan["output"]
    with compute_slot(plan["id"]):
        out.mkdir()
        save(out / "protocol.json", plan)
        pins = {**plan["hashes"], **plan["remoteHashes"]}
        assert all(sha(ROOT / name) == value for name, value in pins.items())
        package = ROOT / ".build" / plan["id"]
        unpack(ROOT / plan["archive"], package, pins[plan["archive"]])
        hw = hardware(plan["resources"], len(plan["cases"]))
        lanes = hw["lanes"]
        save(out / "hardware.json", hw)
        def lane_work(i, cpus):
            for case in plan["cases"][i::len(lanes)]:
                work = out / case["id"]
                work.mkdir()
                with (work / "capture.log").open("x") as log:
                    result = subprocess.run(["taskset", "-c", ",".join(map(str, cpus)), str(ROOT / plan["python"]),
                                             "-I", "-S", "-B", str(Path(__file__).resolve()), "--probe",
                                             str(package), str(ROOT / case["private"]), str(work)], cwd=ROOT,
                                            stdout=log, stderr=subprocess.STDOUT, timeout=600, check=False)
                    if result.returncode:
                        save(work / "failure.json", dict(returncode=result.returncode))
        with ThreadPoolExecutor(max_workers=len(lanes)) as pool:
            futures = [pool.submit(lane_work, i, lane) for i, lane in enumerate(lanes)]
            for future in futures:
                future.result()
        results = {str(p.relative_to(out)): sha(p) for p in sorted(out.glob("case-*/capture.json"))}
        assert all(sha(ROOT / name) == value for name, value in pins.items())
        save(out / "receipt.json", dict(completed=len(results), planned=len(plan["cases"]), lanes=len(lanes),
                                       captures=results, protocol=sha(path), verifiedInputs=len(pins)))
        if len(results) != len(plan["cases"]):
            raise RuntimeError("one or more private capture processes failed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    stage = parser.add_mutually_exclusive_group(required=True)
    stage.add_argument("--probe", nargs=3, type=Path)
    stage.add_argument("--plan", type=Path)
    args = parser.parse_args()
    if args.probe:
        capture(*args.probe)
    else:
        run(args.plan)

"""Compare game returns after different private histories of the same board."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import hashlib
import json
from math import comb
import os
from pathlib import Path
import shutil
import sys
import time
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.paper_clock.study import hardware, save, sha
from benchmarks.v5_deadline_reserve.player import Worker, wire
from benchmarks.v6_live_forks.controller import Seat
from benchmarks.v6_live_forks.family import CONTROL, Game, commit, decide, end, log_game, referee


def play_branch(plan, case, history, seed, destination, limit=None):
    game = Game()
    prefixes = case[history]
    counts = [0, 0]
    with ExitStack() as stack:
        actors = []
        for side in range(2):
            args = SimpleNamespace(brain=str(ROOT / plan["frozen"] / "brain"), engine=str(ROOT / plan["stockfish"]),
                                   seed=seed + 1000000 * side, rounds=24, role="candidate", laboratory=False)
            workers = []
            for role in ("candidate", "standby"):
                worker = Worker(args, role, "wb"[side])
                stack.callback(worker.close)
                workers.append(worker)
            actors.append((args, workers))

        for ply, move in enumerate(prefixes):
            assert end(game) is None
            acting = game.seat
            for side in range(2):
                game.pending[side].append(referee.observation(game.board, side == 0))
            counts[acting] += 1
            for worker in actors[acting][1]:
                deadline = time.monotonic() + 90
                worker.send(wire(counts[acting], "-", move, 180, deadline, game.pending[acting]))
                try:
                    row = worker.read(deadline)
                except RuntimeError as error:
                    raise RuntimeError(f"prefix ply {ply + 1} side {acting}: {error}") from error
                if not row or row["choice"] != move or row["seq"] != counts[acting]:
                    raise RuntimeError(f"forced private prefix failed at ply {ply + 1}")
            game.pending[acting].clear()
            # Prefix work is initialization. Each future begins with identical fresh banks.
            game.clocks[acting] = 178
            assert commit(game, {"move": move}) is None
        assert game.board.fen(en_passant="fen") == case["endpointFEN"]
        assert game.seat == int(case["seat"] == "black") and game.clocks == [180, 180]
        seats = []
        for side, (args, workers) in enumerate(actors):
            seat = Seat(CONTROL, args, "wb"[side], workers, (counts[side], "-"))
            stack.callback(seat.close)
            seats.append(seat)

        signature = []
        while (outcome := end(game)) is None:
            if limit is not None and len(signature) >= limit:
                break
            row, failure = decide(game, seats)
            if failure:
                outcome = failure
                break
            signature.append([row.get(k) for k in ("move", "decisionSource", "positions", "iterations",
                                                    "expansions", "rootWorlds", "tacticalSwaps", "strategy")])
            outcome = commit(game, row)
            if outcome:
                break
        if limit is not None:
            return dict(signature=signature, outcome=outcome)
        log_game(destination, history, game, outcome)
        score = outcome["result"]
        assert score in {"1-0", "0-1", "1/2-1/2"}
        points = 0.5 if score == "1/2-1/2" else float((score == "1-0") == (case["seat"] == "white"))
        return dict(points=points, outcome=outcome, continuationPlies=len(signature))


def study(path):
    plan = json.loads(path.read_text())
    output = ROOT / plan["output"]
    output.mkdir(exist_ok=False)
    shutil.copyfile(path, output / "protocol.json")
    for filename, digest in (plan["hashes"] | plan["remoteHashes"]).items():
        assert sha(ROOT / filename) == digest, filename
    assert json.loads((ROOT / plan["qualification"]).read_text())["sha256"] == plan["archiveSha256"]
    os.environ.update(FOW_TACTICAL32="tactical", FOW_PRIOR_SCRIPT=str(ROOT / "benchmarks/v6_tactical_sampler/server.py"),
                      FOW_PRIOR_MODEL=str(ROOT / plan["frozen"] / "model"), FOW_PRIOR_PYTHON=str(ROOT / plan["modelPython"]),
                      FOW_STREAMED_SEARCH="0", OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1")
    roster = json.loads((ROOT / plan["roster"]).read_text())["cases"]
    seen = {r["opening"] for r in json.loads((ROOT / plan["previousAssignments"]).read_text())}
    cases = []
    for side in ("white", "black"):
        available = [r for r in roster if r["seat"] == side and r["opening"] not in seen]
        cases.extend(sorted(available, key=lambda r: hashlib.sha256(r["opening"].encode()).hexdigest())[:6])
    assert len({r["opening"] for r in cases}) == len(cases) == 12
    save(output / "assignments.json", cases)
    allocation = hardware(plan["resources"], len(cases))
    lanes = allocation["lanes"]
    save(output / "allocation.json", allocation)
    def calibrate(i):
        os.sched_setaffinity(0, lanes[(i // 6) % len(lanes)])
        try:
            values = [play_branch(plan, cases[i], "original", plan["calibrationSeed"] + i, output, 4) for _ in range(2)]
            return dict(id=i, passed=bool(values[0]["signature"]) and values[0] == values[1]
                        and not (values[0]["outcome"] or {}).get("failedSide"), runs=values)
        except RuntimeError as error:
            return dict(id=i, passed=False, error=str(error))
    with ThreadPoolExecutor(min(2, len(lanes))) as pool:
        controls = list(pool.map(calibrate, [0, 6]))
    save(output / "control.json", controls)
    if not all(r["passed"] for r in controls):
        save(output / "result.json", dict(status="same-history control failed", controls=controls))
        return
    def lane_work(lane):
        os.sched_setaffinity(0, lanes[lane])
        records = []
        for i in range(lane, len(cases), len(lanes)):
            deltas = []
            for rep in range(2):
                seed = plan["firstSeed"] + i * 2 + rep
                dest = output / f"family-{i:02d}-seed-{seed}"
                dest.mkdir()
                branches = {}
                for history in (("original", "reordered") if (i + rep) % 2 == 0 else ("reordered", "original")):
                    try:
                        branches[history] = play_branch(plan, cases[i], history, seed, dest)
                    except RuntimeError as error:
                        branches[history] = dict(error=str(error))
                clean = all("points" in b and not b["outcome"]["failedSide"] for b in branches.values())
                delta = branches["original"]["points"] - branches["reordered"]["points"] if clean else None
                save(dest / "pair.json", dict(seed=seed, family=i, branches=branches, clean=clean, delta=delta))
                deltas.append(delta)
            records.append(dict(family=i, deltas=deltas))
        return records
    with ThreadPoolExecutor(len(lanes)) as pool:
        rows = [r for lane in pool.map(lane_work, range(len(lanes))) for r in lane]
    informative = [r["deltas"] for r in rows if all(x is not None and x != 0 for x in r["deltas"])]
    n = len(informative)
    agree = sum(a * b > 0 for a, b in informative)
    probability = sum(comb(n, j) for j in range(agree, n + 1)) / 2**n
    clean = sum(all(x is not None for x in r["deltas"]) for r in rows)
    save(output / "result.json", dict(families=rows, fullyClean=clean, informative=n, sameDirection=agree,
         descriptiveSignTail=probability, qualifiesForIndependentLabelTest=clean>=10 and n>=8 and probability<=.05))


if __name__ == "__main__":
    with compute_slot("Test reproducibility of private-history terminal returns"):
        study(Path(sys.argv[1]).resolve())

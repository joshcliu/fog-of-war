"""Qualify the broad king proposal using the exact four-argument frozen-v5 ledger."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
import importlib.util
import json
import math
from pathlib import Path
from random import Random
import sys
from time import perf_counter

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.king_posterior.build import ADAPTER, FORECAST, RATES
from benchmarks.king_support.cost import request
from benchmarks.submission_composition.study import read, save, sha


def restore(parent, history, seed):
    import chess
    import fow_rust
    from benchmarks.misty_bridge.adapter import PrivateHistory
    assert Path(fow_rust.__file__).resolve().is_relative_to(parent / "correctness/native")
    spec = importlib.util.spec_from_file_location("verified_release_ledger", parent / ADAPTER)
    adapter = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = adapter
    spec.loader.exec_module(adapter)
    side = history["side"] == "white"
    private = PrivateHistory(side)
    ledger = adapter.LedgerEnumerator(side, seed)
    deadline = perf_counter() + 120
    consumed = set()
    for ply, view in enumerate(history["observations"]):
        move = None
        if ply and (ply % 2 == 1) == side:
            key = str(ply - 1)
            move = chess.Move.from_uci(history["ownMoves"][key])
            assert move in private.legal_moves()
            consumed.add(key)
        obs = private.accept(view)
        if ply:
            ledger.append(move, obs)
            while not ledger.native.finished():
                if perf_counter() >= deadline:
                    raise TimeoutError("frozen v5 belief replay")
                ledger.native.advance(.025, 4096)
    assert consumed == set(history["ownMoves"])
    assert ledger.native.audit_queue() and ledger.native.endpoint() == len(history["observations"]) - 1
    return ledger.native


def measure(task):
    i, game, plan = task
    from benchmarks.checkpoint_routing.paired_reply import setup
    parent = ROOT / plan["parentPackage"]
    setup(parent, False)
    from benchmarks.king_support.proposal import select
    from benchmarks.conditional_king.policy import Reader, predict
    from benchmarks.private_danger.histogram import king_square
    from referee import FowBoard, observation

    out = ROOT / plan["output"]
    history = request(game)
    result = dict(index=i, seed=game["seed"], side=game["side"], eligible=False)
    if history:
        save(out / f"private-{i:02}.json", history)
        seed = plan["samplingSeed"] + i
        native = restore(parent, history, seed)
        result.update(size=native.size(), ply=len(history["observations"]) - 1)
        reader = Reader(game["side"] == "white", read(ROOT / RATES)["rates"])
        for view in history["observations"]:
            reader.accept(view)
        model = read(ROOT / FORECAST / "model.json")
        timings, locations, signatures = [], [], []
        if native.size() >= 32:
            for draw in range(3):
                rng = Random(seed + 1000 * (1 + draw))
                start = perf_counter()
                indices = rng.sample(range(native.size()), min(1000, native.size()))
                pool = native.get_by_index(indices)
                state = rng.getstate()
                fens, weights, counts = select(pool, reader, model, 32, rng)
                timings.append(1000 * (perf_counter() - start))
                locations.append(len(counts))
                assert len(set(indices)) == len(pool) == len(indices)
                assert len(fens) == len(set(fens)) == 32 and set(fens) <= set(pool)
                assert all(observation(FowBoard(f), reader.white) == history["observations"][-1] for f in fens)
                assert all(w > 0 for w in weights) and math.isclose(sum(weights), 32.)
                square_mass = Counter()
                for f, w in zip(fens, weights, strict=True):
                    square_mass[king_square(f, "k" if reader.white else "K")] += w / 32.
                features = reader.features(counts)
                posterior = dict(zip(features["squares"], predict(features, model), strict=True))
                represented = sum(posterior[s] for s in square_mass)
                assert all(math.isclose(m, posterior[s] / represented) for s,m in square_mass.items())
                assert len(counts) > 32 or square_mass.keys() == counts.keys()
                rng.setstate(state)
                assert (fens, weights, counts) == select(pool, reader, model, 32, rng)
                signatures.append(sha256(json.dumps([fens,weights]).encode()).hexdigest())
            result.update(eligible=True, timesMs=timings, locations=locations, hashes=signatures)
    save(out / f"case-{i:02}.json", result)
    return result


def run(plan):
    import numpy as np
    out = ROOT / plan["output"]
    with compute_slot(plan["id"]):
        out.mkdir(exist_ok=False)
        save(out / "protocol.json", plan)
        for name, digest in {**plan["hashes"], **plan["remoteHashes"]}.items():
            assert sha(ROOT / name) == digest, name
        origin = ROOT / plan["origin"]
        parent = read(origin / "protocol.json")
        assert read(origin / "review.json")["games"] == 128
        tasks = []
        for game in parent["games"]:
            if game["seed"] not in plan["seeds"] or game["arm"] != "posterior" or game["opponent"] != "frozen":
                continue
            folder = origin / game["arm"] / game["id"] / "game"
            assert read(folder / "audit.json")["passed"]
            tasks.append(dict(folder=str(folder.relative_to(ROOT)), side=game["color"], seed=game["seed"],
                              replayHash=sha(folder / "replay.json"), traceHash=sha(folder / "candidate.jsonl")))
        tasks.sort(key=lambda g: (g["seed"], g["side"]))
        assert len(tasks) == 12 and len({(g["seed"], g["side"]) for g in tasks}) == 12
        save(out / "inputs.json", tasks)
        with ProcessPoolExecutor(max_workers=4) as workers:
            rows = list(workers.map(measure, [(i, g, plan) for i, g in enumerate(tasks)]))
        ok = [r for r in rows if r["eligible"]]
        times = [v for r in ok for v in r["timesMs"]]
        p95 = float(np.quantile(times,.95)) if times else None
        ambiguous = sum(max(r["locations"]) > 1 for r in ok)
        passed = bool(len(ok) >= 6 and len({r["side"] for r in ok}) == 2 and ambiguous >= 4
                      and p95 <= 20 and max(times) <= 40)
        result = dict(passed=passed, eligible=len(ok), ambiguous=ambiguous, total=len(rows), p95Ms=p95,
                      medianMs=float(np.median(times)) if times else None, maxMs=max(times) if times else None)
        save(out / "review.json", result)
        print(result, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--plan", type=Path, required=True)
    plan = read(parser.parse_args().plan)
    sys.path.append(str(ROOT / plan["parentPackage"] / "runtime/site-packages"))
    run(plan)

"""Seal deployable private exchange forecasts before fetching the prospective terminal comparisons."""
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
import json
import platform
import statistics
import subprocess
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
from referee import FowBoard, fow_moves, observation, outcome, position_key
from benchmarks.compute_slot import compute_slot
from benchmarks.persistent_opponent.private_context import encode
from benchmarks.submission_composition.study import read, save, sha
from research.private_exchange_forecast import PrivateExchangeForecast

PROTOCOL = Path(__file__).with_name("private_exchange_protocol.json")


def value(board, white):
    return sum(weight*(len(board.pieces(kind, white))-len(board.pieces(kind, not white)))
               for kind, weight in enumerate((1, 3, 3, 5, 9), 1))


def key(move):
    return move.from_square | move.to_square << 6 | (move.promotion or 0) << 12


def verify(example, forced, uniforms, predictor):
    board = FowBoard(example["fen"])
    focal = board.turn
    initial = value(board, focal)
    repetitions = Counter({position_key(board): 1})
    moves = []
    for ply in range(9):
        terminal = outcome(board, repetitions)
        if terminal or ply == 8:
            break
        if not ply:
            move = board.parse_uci(forced)
        else:
            menu = sorted(fow_moves(board), key=lambda m: (m.from_square, m.to_square, m.promotion or 0))
            keys, features = encode(observation(board, board.turn), board.turn, menu)
            logits = np.asarray(predictor.model.logits)[keys] + np.asarray(predictor.model.weights)[features].sum(axis=1)
            mass = np.exp(logits - logits.max())
            cdf = np.cumsum(.95 * mass/mass.sum() + .05/len(menu))
            move = menu[min(int(np.searchsorted(cdf, uniforms[ply-1], side="right")), len(menu)-1)]
        moves.append(key(move))
        board.push(move)
        repetitions[position_key(board)] += 1
    if terminal:
        score = {"1-0": 100 if focal else -100, "0-1": -100 if focal else 100, "1/2-1/2": 0}[terminal[0]]
    else:
        score = value(board, focal)-initial
    assert (moves, score, bool(terminal)) == (example["moves"], example["score"], example["terminal"])


def main():
    protocol = read(PROTOCOL)
    plan = read(ROOT/protocol["originsPlan"])
    params = read(ROOT/protocol["responseModel"])
    out = ROOT/protocol["output"]
    assert not (ROOT/plan["output"]/"review.json").exists(), "prospective seal must precede result collection"
    out.mkdir(exist_ok=False)
    library = out/"private_exchange.so"
    native = Path(__file__).with_name("private_exchange.cpp")
    subprocess.run(["c++", "-std=c++17", "-O3", "-fPIC", "-shared", str(native), "-o", str(library)], check=True)
    forecast = PrivateExchangeForecast(library, ROOT/params["lookup"], ROOT/params["head"])
    predictions = []
    for case in plan["cases"].values():
        history = read(ROOT/plan["discovery"]/case["id"]/(case["side"]+"-private.json"))
        path = ROOT/case["sourceFolder"]/"candidate.jsonl"
        row = next(r for r in map(json.loads, path.read_text().splitlines()) if r["ply"] == case["ply"])
        assert row["digest"] == case["proposal"]["logDigest"] and sha(path) == plan["remoteHashes"][str(path.relative_to(ROOT))]
        prediction = forecast.choose(history, row["roots"], case["actions"])
        for action, example in zip(case["actions"], prediction.get("examples", [])):
            verify(example, action, forecast.quantiles(history), forecast)
        predictions.append(dict(origin=case["id"], native=case["native"], menu=case["actions"], **prediction))
    paths = [PROTOCOL, ROOT/protocol["originsPlan"], native, Path(__file__), ROOT/"research/private_exchange_forecast.py",
             ROOT/"benchmarks/contextual_search/kernel.py", ROOT/"benchmarks/contextual_search/history.cpp",
             ROOT/"benchmarks/persistent_opponent/private_context.py", ROOT/"native/belief.cpp", ROOT/"vendor/mit-starter/referee.py",
             ROOT/params["lookup"], ROOT/params["head"], library]
    save(out/"choices.json", predictions)
    result = dict(sealedAt=datetime.now(timezone.utc).isoformat(), changes=sum(r["action"] != r["native"] for r in predictions),
                  abstained=sum(r["abstention"] is not None for r in predictions), cases=len(predictions),
                  simulations=sum(r["simulations"] for r in predictions), processor=platform.machine(),
                  medianSeconds=statistics.median(r["seconds"] for r in predictions),
                  checkedTrajectories=sum(len(r.get("examples",[])) for r in predictions),
                  predictions=sha(out/"choices.json"), pins={str(p.relative_to(ROOT)):sha(p) for p in paths})
    save(out/"seal.json", result)
    print({k:v for k,v in result.items() if k!="pins"})


if __name__ == "__main__":
    with compute_slot("seal private eight-ply exchange policy against fresh terminal returns"):
        main()

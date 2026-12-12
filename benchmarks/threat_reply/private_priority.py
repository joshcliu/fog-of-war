"""Compare one threat proposal per private position, keeping proposal frequency fixed."""
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]

import chess
from referee import FowBoard, fow_moves, observation
from benchmarks.compute_slot import compute_slot
from benchmarks.contextual_search.kernel import Model
from benchmarks.search_value_checkpoint.study import metrics
from benchmarks.submission_composition.study import read, save, sha
from benchmarks.threat_reply.lead_cases import can_take_king

SOURCE = ROOT / "results/threat-reply-ranked-private-offers-2026-11-16.json"
OUT = ROOT / "results/local-threat-reply-private-priority-2026-11-16"
PLAN = ROOT / "benchmarks/plans/contextual-history-and-replies-2026-11-16-v1.json"
LIB = ROOT / "results/local-contextual-history-2026-11-16-v1/context.so"


@lru_cache(maxsize=1)
def model():
    trained = read(PLAN)
    return Model.load(LIB, ROOT/trained["lookup"], ROOT/trained["head"])


@lru_cache(maxsize=16384)
def reply_probabilities(view, side, keys):
    return model().probabilities(view, side, keys)


@lru_cache(maxsize=16384)
def check_probabilities(fen):
    board = FowBoard(fen)
    side = board.turn
    moves = sorted(fow_moves(board), key=lambda m:m.uci())
    keys = tuple(m.from_square | (m.to_square << 6) | ((m.promotion or 0) << 12) for m in moves)
    probabilities = reply_probabilities(observation(board, side), side, keys)
    assert len(probabilities) == len(moves) and abs(sum(probabilities)-1) < 1e-9
    attacks = {}
    for m, probability in zip(moves, probabilities, strict=True):
        board.push(m)
        if board.is_check() and not can_take_king(board) and board.halfmove_clock < 100:
            attacks[m.uci()] = probability
        board.pop()
    return attacks


def select(roots, view, own, side, native):
    if native is None:
        return dict(native=None, geometric=None, modeled=None)
    geom, modeled = Counter(), Counter()
    move = chess.Move.from_uci(own)
    for fen, n in Counter(roots).items():
        board = FowBoard(fen)
        if board.turn != side or observation(board, side) != view or move not in fow_moves(board):
            continue
        board.push(move)
        if can_take_king(board) or board.halfmove_clock >= 100:
            continue
        for uci, probability in check_probabilities(board.fen(en_passant="fen")).items():
            geom[uci] += n
            modeled[uci] += n*probability
    def best(weights):
        return min(weights, key=lambda m:(-weights[m],m)) if weights else native
    return dict(native=native, geometric=best(geom), modeled=best(modeled))


def persist(path, record):
    if path.exists():
        assert record == read(path)
    else:
        save(path, record)


def study():
    source = read(SOURCE)["studies"]
    inputs = read(PLAN)
    forecasts = []
    for study, data in source.items():
        output, arm = study.split("/")
        for case in data["rows"]:
            folder = ROOT / "results" / output / arm / case["id"] / "game"
            row = next(r for r in metrics(folder/"candidate.jsonl") if r["ply"] == case["ply"])
            color = case["id"].rsplit("-",1)[1]
            view = read(folder/"replay.json")["frames"][row["ply"]][color]
            picks = select(row["roots"], view, row["move"], color == "white", case["mostFrequent"])
            forecasts.append(dict(study=study, id=case["id"], ply=row["ply"], role=case["role"], **picks))
    OUT.mkdir(exist_ok=True)
    sealed = OUT/"forecasts.json"
    persist(sealed, forecasts)
    labels = {(s,c["id"],c["ply"]):c for s,d in source.items() for c in d["rows"]}
    counts = defaultdict(Counter)
    for pred in read(sealed):
        actual = labels[pred["study"],pred["id"],pred["ply"]]
        counter = counts[pred["study"]+"/"+pred["role"]]
        counter.update(positions=1, active=bool(pred["native"]), real=actual["actualCheck"])
        for method in ("native","geometric","modeled"):
            assert bool(pred[method]) == bool(pred["native"])
            # Precomputed pure-geometry hit counts exclude checks that lose the attacker immediately.
            hit = actual["actualCheck"] and actual["trueCheckRoots"] > 0 and pred[method] == actual["incoming"]
            counter.update({method:int(hit)})
    summary = {k:dict(v) for k,v in counts.items()}
    for s,d in source.items():
        for role in ("reference","beforeLoss"):
            assert summary[s+"/"+role]["native"] >= d["summary"][role]["topExact"]
    result = dict(counts=summary, forwardForecasts=sha(sealed), native=sha(SOURCE), predictorCode=sha(Path(__file__)),
                  plan=sha(Path(__file__).with_name("private_priority_design.json")),
                  inputs={k:sha(ROOT/inputs[k]) for k in ("lookup","head")}, library=sha(LIB))
    persist(OUT/"review.json",result)
    print(json.dumps(summary))


if __name__ == "__main__":
    with compute_slot("compare private opponent threat proposals at fixed frequency"):
        study()

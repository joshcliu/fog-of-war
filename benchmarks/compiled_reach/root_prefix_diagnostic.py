"""Measure how well a private-root prefix chooses one shared Fog-legal move."""
import hashlib
import json
import math
import sys
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]

from referee import FowBoard, fow_moves, observation
from benchmarks.compute_slot import compute_slot
from benchmarks.leaf_learning.closed_review import material
from benchmarks.submission_composition.study import read, save, sha


def evaluate_root(fen, side, view):
    board = FowBoard(fen)
    if board.turn != side or observation(board, side) != view:
        raise ValueError("Private root disagrees with the observed position")
    values = {}
    danger = {}
    for action in fow_moves(board):
        board.push(action)
        try:
            captured = board.king(not side) is None
            exposed = not captured and board.is_attacked_by(not side, board.king(side))
            if captured:
                value = 1.0
            elif exposed:
                value = -1.0
            else:
                value = math.tanh(material(board, side) / 5)
            values[action.uci()] = value
            danger[action.uci()] = int(exposed)
        finally:
            board.pop()
    return values, danger


def analyze(game):
    trace = game / "candidate.jsonl"
    digest = sha(trace)
    name = game.parent.name
    rows = (json.loads(line) for line in trace.read_text().splitlines())
    eligible = (row for row in rows if row["source"] == "search" and len(row["roots"]) == 128)
    def order(row):
        return hashlib.sha256(f"prefix-v1|{name}|{row['ply']}".encode()).digest()
    case = min(eligible, key=order, default=None)
    if case is None:
        raise ValueError("No eligible searched decision")
    color = read(game / "spec.json")["color"]
    ply = case["ply"]
    assert case["snapshot"]["endpoint"] == case["endpoint"] == ply
    assert case["snapshot"]["digest"] == case["digest"]
    view = read(game / "replay.json")["frames"][ply][color]
    roots = case["roots"]
    used = roots[:32] + roots[-64:]
    tables = {fen: evaluate_root(fen, color == "white", view) for fen in dict.fromkeys(used)}
    menu = sorted(tables[used[0]][0])
    if not menu or any(set(v) != set(menu) for v, _ in tables.values()):
        raise ValueError("Private draws disagree on legal moves")
    def average(draws, field):
        return {m: mean(tables[fen][field][m] for fen in draws) for m in menu}
    def best(values):
        return min(menu, key=lambda m: (-values[m], m))
    reference = average(roots[-64:], 0)
    exposure = average(roots[-64:], 1)
    choices = {"firstLegal": menu[0]}
    for size in (1, 8, 32):
        choices[str(size)] = best(average(roots[:size], 0))
    methods = {
        method: {"move": m, "exposure": exposure[m], "regret": max(reference.values()) - reference[m]}
        for method, m in choices.items()
    }
    return {"game": name, "ply": ply, "traceSha256": digest, "methods": methods,
            "distinctHeldOut": len(set(roots[-64:])), "distinct8": len(set(roots[:8])),
            "sharedFens8WithHeldOut": len(set(roots[:8]) & set(roots[-64:]))}


def run(protocol):
    games = sorted((ROOT / protocol["source"]).glob("population-*/game"))
    if len(games) != 48:
        raise ValueError(f"Expected 48 recorded games, got {len(games)}")
    rows, failures = [], []
    for game in games:
        try:
            rows.append(analyze(game))
        except (AssertionError, ValueError) as error:
            failures.append({"game": game.parent.name, "error": str(error) or "Endpoint mismatch"})
    summary = {
        method: {metric: mean(r["methods"][method][metric] for r in rows)
                 for metric in ("regret", "exposure")}
        for method in ("firstLegal", "1", "8", "32")
    } if rows else {}
    change = [r["methods"]["8"]["exposure"] - r["methods"]["firstLegal"]["exposure"] for r in rows]
    return {"eligible": len(rows), "failures": failures, "summary": summary, "cases": rows,
            "eightRootExposureLower": sum(v < 0 for v in change),
            "eightRootExposureHigher": sum(v > 0 for v in change),
            "developmentGate": len(rows) == 48 and summary["8"]["regret"] < summary["firstLegal"]["regret"]
                               and summary["8"]["exposure"] <= summary["firstLegal"]["exposure"]}


if __name__ == "__main__":
    plan, output = map(Path, sys.argv[1:])
    if output.exists():
        raise FileExistsError(output)
    with compute_slot("offline private-root prefix panel"):
        report = run(read(plan))
        report["protocolSha256"] = sha(plan)
        save(output, report)

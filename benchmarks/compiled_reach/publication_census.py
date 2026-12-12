"""Postgame census of time spent on final move checks and their recorded alternatives."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median, quantiles
import hashlib
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from referee import FowBoard, chess, fow_moves, observation


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def exposed(board, move):
    side = board.turn
    board.push(move)
    try:
        king = board.king(side)
        return bool(board.king(not side) is not None and
                    (king is None or board.is_attacked_by(not side, king)))
    finally:
        board.pop()


def alternatives(row):
    completed = [g for g in row["guards"] if g["completed"]]
    if not completed:
        return
    yield "initial_guard_input", row["guards"][0]["input"]
    anytime = row.get("anytimeSearch") or {}
    if (anytime.get("usedCheckedCheckpoint") and row["guardIncomplete"]
            and completed[-1]["output"] != row["move"]):
        yield "displaced_completed_proposal", completed[-1]["output"]


def summarize_rows(rows):
    counts = Counter()
    times = []
    for row in rows:
        counts["decisions"] += 1
        counts["search_decisions"] += row["iterations"] > 0 if row["iterations"] else 0
        counts["belief_missing"] += row["currentWorlds"] == 0
        counts["incomplete_turns"] += bool(row["guardIncomplete"])
        if row["guards"]:
            times.append(sum(g["seconds"] for g in row["guards"]))
        for g in row["guards"]:
            counts[g["name"] + "_calls"] += 1
            counts[g["name"] + "_complete"] += g["completed"]
            counts[g["name"] + "_changes"] += g["input"] != g["output"] and g["completed"]
    counts["distinct_guard_seconds"] = sum(times)
    counts["actor_seconds"] = sum(r["decisionSeconds"] for r in rows)
    return counts, times


def scan(study, output):
    pins = {}
    cells = defaultdict(Counter)
    timings = defaultdict(list)
    events = []
    plan = json.loads((study / "protocol.json").read_text())
    groups = {(g["id"], g["arm"]) for g in plan["games"] if g["stage"] == "population"}
    for game_id, arm in sorted(groups):
        folder = study / arm / game_id / "game"
        for name in ("summary.json", "replay.json", "candidate.jsonl", "opponent.jsonl",
                     "candidate.launch.json", "opponent.launch.json"):
            f = folder/name
            pins[str(f.relative_to(ROOT))] = digest(f)
        record = json.loads((folder/"summary.json").read_text())
        replay = json.loads((folder/"replay.json").read_text())
        assert record["id"] == game_id and replay["result"] == record["result"]
        if record["failure"]:
            raise ValueError(f"Requires explicit forfeit accounting for {game_id}")
        frames = replay["frames"]
        for role in ("candidate", "opponent"):
            side = record["color"] if role == "candidate" else {"black":"white", "white":"black"}[record["color"]]
            bot = json.loads((folder/(role+".launch.json")).read_text())["candidate"]
            assert replay[side] == bot
            key = record["opponent"] + "/" + bot
            rows = [json.loads(line) for line in (folder/(role+".jsonl")).read_text().splitlines()]
            counts, times = summarize_rows(rows)
            cells[key].update(counts)
            cells[key]["games"] += 1
            timings[key].extend(times)
            by_ply = {r["ply"]:r for r in rows}
            board = FowBoard()
            for at, frame in enumerate(frames[1:]):
                played = chess.Move.from_uci(frame["move"])
                if board.turn == (side == "white"):
                    row = by_ply[at]
                    assert row["move"] == frame["move"] and observation(board,board.turn) == frames[at][side]
                    for kind, other in alternatives(row):
                        cells[key][kind + "_available"] += 1
                        if other == row["move"]:
                            continue
                        alternative = chess.Move.from_uci(other)
                        menu = list(fow_moves(board))
                        assert alternative in menu and played in menu
                        actual, hypothetical = exposed(board,played), exposed(board,alternative)
                        cells[key][kind + "_different"] += 1
                        cells[key][kind + "_played_only_fatal"] += actual and not hypothetical
                        cells[key][kind + "_alternative_only_fatal"] += hypothetical and not actual
                        if kind == "displaced_completed_proposal" or actual != hypothetical:
                            events.append(dict(game=game_id, side=side, bot=bot, ply=at, kind=kind,
                                played=row["move"], alternative=other, playedExposed=actual,
                                alternativeExposed=hypothetical, currentWorlds=row["currentWorlds"]))
                board.push(played)
    for key,t in timings.items():
        if t:
            cells[key].update(guardedTurns=len(t),medianGuardSeconds=median(t),
                              p90GuardSeconds=quantiles(t,n=10,method="inclusive")[8])
    with output.open("x") as f:
        json.dump(dict(study=str(study.relative_to(ROOT)),games=len(groups),cells=cells,
                       events=events,inputs=pins),f,indent=2,allow_nan=False)
        f.write("\n")
    print(json.dumps(cells,indent=2))


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("study",type=Path)
    p.add_argument("output",type=Path)
    a=p.parse_args()
    with compute_slot("closed publication census"):
        scan(a.study.resolve(), a.output)

"""Rebuild the private observations and final verdict for every RC22 parent and forced action."""
from collections import Counter
import json
from math import isclose
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "rc21_matched_work"))
from grade import check_frames, read, unzip
from replay import referee, replay, verdict


def verify_event(folder, board, counts, parent_frame, parent_action, repeat_count):
    origin = read(folder / "origin.json")
    summary = read(folder / "result.json")
    moves = set(origin["moves"].values())
    if (origin["ply"] != parent_frame["ply"] or origin["moves"]["stock"] != parent_action
            or len(moves) < 2 or summary["moves"] != origin["moves"]):
        raise ValueError(f"Invalid alternative or stock action in {folder}")
    repetitions = {entry["repeat"]: entry for entry in summary["repeats"]}
    if set(repetitions) != set(range(repeat_count)) or len(summary["repeats"]) != repeat_count:
        raise ValueError(f"Incomplete or duplicate repeats in {folder}")
    side = int(not board.turn)
    expected = origin["postStockClocks"].copy()
    expected[side] += 2.0 - origin["commonDebit"]
    totals = Counter()
    for i, repeat in repetitions.items():
        if set(repeat["outcomes"]) != moves:
            raise ValueError(f"Actions missing at repeat {i} in {folder}")
        for move in moves:
            tail = unzip(folder / f"tail-{i}-{move}.json.gz")
            frames = tail["frames"]
            if not frames or frames[0]["move"] != move or move != tail["move"]:
                raise ValueError(f"Incorrect forced action in {folder} repeat {i}")
            if (not all(isclose(a, b, rel_tol=0, abs_tol=1e-8)
                        for a, b in zip(tail["startClocks"], expected, strict=True))
                    or frames[0]["clocks"] != [round(t, 6) for t in tail["startClocks"]]):
                raise ValueError(f"Incorrect fork clock in {folder} repeat {i}")
            check_frames([parent_frame, *frames])
            child = board.copy()
            child_counts = counts.copy()
            replay(child, child_counts, frames)
            end = tail["ending"]
            if (verdict(child, child_counts) != (end["result"], end["reason"])
                    or end != repeat["outcomes"][move] or end["failedSide"] is not None):
                raise ValueError(f"Terminal verdict differs in {folder} repeat {i}")
            totals["branches"] += 1
            totals["branchPlies"] += len(frames)
    totals["changedDecisions"] += 1
    return totals


def verify(directory):
    plan = read(directory / "protocol.json")
    origins = plan["origins"]
    totals = Counter(origins=0, parentPlies=0, changedDecisions=0, branches=0, branchPlies=0)
    for pair in range(origins["familyCount"]):
        for color in origins["colors"]:
            d = directory / "lab-build" / f"origin-{pair:02d}-{color}"
            end = read(d / "result.json")
            prefix = unzip(d / "prefix.json.gz")
            frames = prefix["frames"]
            check_frames(frames)
            board = referee.FowBoard()
            counts = Counter({referee.position_key(board): 1})
            if frames[0] != referee.make_frame(board, [180., 180.]):
                raise ValueError(f"Initial observations or clocks differ in {d}")
            # A matched event must exist for every completed decision with two distinct moves.
            expected_events = set()
            for receipt in d.glob("decision-*.json"):
                work = read(receipt)
                if work["incomplete"]:
                    continue
                a = work["answers"]
                if len({a["paired"]["stockMove"], a["paired"]["move"], a["independent"]["move"]}) > 1:
                    expected_events.add(int(receipt.stem.split("-")[-1]))
            events = {}
            for folder in d.glob("event-*"):
                origin = read(folder / "origin.json")
                events[origin["ply"]] = (origin["seq"], folder)
            if expected_events != set(end["events"]) or expected_events != {seq for seq, _ in events.values()}:
                raise ValueError(f"Changed-decision coverage differs in {d}")
            for before, after in zip(frames, frames[1:]):
                item = events.pop(before["ply"], None)
                if item:
                    if bool(board.turn) != (color == "white"):
                        raise ValueError(f"Unexpected mover at {item[1]}")
                    totals.update(verify_event(item[1], board, counts, before, after["move"],
                                               plan["repeats"]["perChangedDecision"]))
                replay(board, counts, [after])
            if events or verdict(board, counts) != tuple(end["terminal"]):
                raise ValueError(f"Inconsistent stock ending in {d}")
            totals["origins"] += 1
            totals["parentPlies"] += len(frames) - 1
    return dict(totals, allMovesLegal=True, bothPrivateViewsVerified=True, terminalVerdictsVerified=True)


if __name__ == "__main__":
    print(json.dumps(verify(Path(sys.argv[1])), indent=2))

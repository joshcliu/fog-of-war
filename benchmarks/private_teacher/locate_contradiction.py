"""Find the first impossible private view following a fully represented small pool."""
import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
import chess
from referee import FowBoard, fow_moves, observation
from benchmarks.compute_slot import compute_slot


def locate(folder, episode):
    side = episode["side"]
    white = side == "white"
    stop = episode["startPly"]
    private_path = folder / f"{side}-private.json"
    trace_path = folder / side / "private-rpc.jsonl"
    private = json.loads(private_path.read_bytes())
    views = private["observations"]
    rows = {}
    for line in trace_path.read_text().splitlines():
        message = json.loads(line)
        reply = message["value"]
        if message["direction"] == "output" and "row" in reply:
            rows[reply["ply"]] = reply["row"]
    assert rows[stop]["enumerationComplete"] and rows[stop]["currentWorlds"] == 0
    anchors = [ply for ply, row in rows.items() if stop - 9 <= ply < stop
               and row["enumerationComplete"] and row["currentWorlds"] > 0
               and len(set(row["roots"])) == row["currentWorlds"]]
    audit = dict(game=episode["game"], side=side, firstEmergencyPly=stop, steps=[],
                 privateSha256=hashlib.sha256(private_path.read_bytes()).hexdigest(),
                 traceSha256=hashlib.sha256(trace_path.read_bytes()).hexdigest())
    if not anchors:
        return audit | {"status": "no fully logged complete anchor in preceding nine plies"}
    anchor = max(anchors)
    boards = {fen: FowBoard(fen) for fen in rows[anchor]["roots"]}
    assert all(observation(board, white) == views[anchor] for board in boards.values())
    for ply in range(anchor, stop):
        if len(boards) > 2500:
            return audit | {"status": "diagnostic board limit"}
        own = (ply % 2 == 0) == white
        move = private["ownMoves"][str(ply)] if own else None
        values = [Counter() for _ in range(64)]
        matches = {}
        count = 0
        for board in boards.values():
            assert board.turn == (ply % 2 == 0)
            for action in fow_moves(board):
                if own and action.uci() != move:
                    continue
                child = board.copy(stack=False)
                child.push(action)
                view = observation(child, white)
                count += 1
                for square, char in enumerate(view):
                    values[square][char] += 1
                if view == views[ply + 1]:
                    matches[child.fen(en_passant="fen")] = child
        row = rows.get(ply + 1)
        if row and matches:
            # A sample of a bigger pool does not establish complete reconstruction.
            if row["currentWorlds"] != len(matches) or not set(row["roots"]).issubset(matches):
                return audit | {"status": "intermediate logged pool differs"}
        contradictions = {
            chess.square_name(s): dict(before=views[ply][s], observed=char, predicted=values[s])
            for s, char in enumerate(views[ply + 1]) if char not in values[s]
        }
        audit["steps"].append(dict(ply=ply, ownMove=move, parents=len(boards), branches=count,
                                   distinctMatches=len(matches), contradictingSquares=contradictions))
        if not matches:
            return audit | {"status": "empty after own move" if own else "empty after opponent move"}
        boards = matches
    return audit | {"status": "reconstruction still nonempty"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("collection", type=Path)
    parser.add_argument("episode_report", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    episodes = json.loads(args.episode_report.read_bytes())
    assert episodes["trainingOnly"]
    report = []
    with compute_slot("historical-private-view-contradictions"):
        for episode in episodes["episodes"]:
            if not episode["complete"][0]:
                continue
            folder = args.collection / f"game-{episode['game']:04d}"
            assert json.loads((folder / "result.json").read_bytes())["spec"]["split"] == "train"
            report.append(locate(folder, episode))
        with args.output.open("x") as handle:
            json.dump(dict(episodes=report, sourceReport=str(args.episode_report),
                           scriptSha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()),
                      handle, indent=2, allow_nan=False)
            handle.write("\n")


if __name__ == "__main__":
    main()

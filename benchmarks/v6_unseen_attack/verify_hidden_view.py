"""Explain the first held-out unchanged-sight prediction that failed with an uncapped pool."""
from collections import Counter
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
import referee
from benchmarks.compute_slot import compute_slot
from benchmarks.v6_unseen_attack.study import replay


def private_worlds(frames, side, end):
    """Preserve distinct paths and their repetition counts until the requested endpoint."""
    color = "white" if side else "black"
    start = referee.FowBoard()
    paths = [(start, Counter({referee.position_key(start): 1}))]
    sizes = []
    for ply in range(end):
        want = frames[ply + 1][color]
        actual = frames[ply + 1]["move"] if ply % 2 == int(not side) else None
        survivors = []
        for board, counts in paths:
            for move in referee.fow_moves(board):
                if actual is not None and move.uci() != actual:
                    continue
                after = board.copy(stack=False)
                after.push(move)
                if referee.observation(after, side) != want:
                    continue
                next_counts = counts.copy()
                next_counts[referee.position_key(after)] += 1
                if referee.outcome(after, next_counts) is None:
                    survivors.append((after, next_counts))
        paths = survivors
        sizes.append(len(paths))
    return {b.fen(en_passant="fen"): b for b, _ in paths}, sizes


def compare(board, side, choice, alternate):
    views = []
    menus = []
    for action in (choice, alternate):
        move = referee.chess.Move.from_uci(action)
        assert move in referee.fow_moves(board)
        child = board.copy(stack=False)
        child.push(move)
        views.append(referee.observation(child, not side))
        menus.append({m.uci() for m in referee.fow_moves(child)})
    differing = [referee.chess.square_name(i) for i, (a, b) in enumerate(zip(*views)) if a != b]
    return differing, menus[0] == menus[1]


def run():
    out = ROOT / "results/local-v6-unseen-attacks-2026-11-21-v1"
    changes = json.loads((out / "heldout-replay-review.json").read_text())["firstChanges"]
    case = next(c for c in changes if c["reason"] == "different view" and
                c["compressions"] == 0 and c["worlds"] <= 64)
    frames = replay(case["game"])["frames"]
    side = case["color"] == "white"
    worlds, path_counts = private_worlds(frames, side, case["ply"])
    assert len(worlds) == case["worlds"]
    verdicts = {fen: compare(board, side, case["native"], case["alternate"])
                for fen, board in worlds.items()}
    # Reveal the actual path only to grade the completed private reconstruction.
    truth = referee.FowBoard()
    for frame in frames[1:case["ply"] + 1]:
        truth.push_uci(frame["move"])
    diff, menu_same = verdicts[truth.fen(en_passant="fen")]
    assert diff
    result = dict(game=case["game"], color=case["color"], ply=case["ply"],
                  native=case["native"], alternate=case["alternate"],
                  privatePathCounts=path_counts, exactWorlds=len(worlds), sampledWorlds=8,
                  differentSight=sum(bool(d) for d, _ in verdicts.values()),
                  differentMenu=sum(not m for _, m in verdicts.values()),
                  actualDifferenceSquares=diff, actualMenuSame=menu_same)
    path = out / "unchanged-view-counterexample.json"
    if path.exists():
        assert json.loads(path.read_text()) == result
    else:
        path.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result))


if __name__ == "__main__":
    with compute_slot("Verify a sampled opponent sight against all private paths"):
        run()

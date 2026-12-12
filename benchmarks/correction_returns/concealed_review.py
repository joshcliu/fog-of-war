"""Audit threat-response labels using the legal king capture, and score raw games."""
from collections import Counter, defaultdict
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
from referee import FowBoard, fow_moves
from benchmarks.belief_value.data import read, save, sha
from benchmarks.compute_slot import compute_slot

PLAN = ROOT / "benchmarks/plans/local-concealed-threats-2026-11-14.json"


def capture_origins(board, side):
    other = board.copy(stack=False)
    if other.turn != side:
        other.turn = side
        other.ep_square = None
    target = other.king(not side)
    return {move.from_square for move in fow_moves(other) if move.to_square == target}


def verify_arena(games, manifest):
    paths = {entry["id"]: ROOT / entry["path"] for entry in manifest["games"]}
    strata = defaultdict(Counter)
    examples = []
    counts = Counter()
    for game in games:
        path = paths[game["id"]]
        assert sha(path) == game["sha256"]
        frames = read(path)["frames"]
        claimed = {row["ply"]: row for row in game["events"]}
        board = FowBoard()
        for ply, frame in enumerate(frames[:-1]):
            played = frames[ply + 1]["move"]
            origins = capture_origins(board, not board.turn)
            assert bool(origins) == (ply in claimed)
            if origins:
                row = claimed[ply]
                options = fow_moves(board)
                escapes = []
                for move in options:
                    board.push(move)
                    if not capture_origins(board, board.turn):
                        escapes.append(move.uci())
                    board.pop()
                side = "white" if board.turn else "black"
                same = frames[ply-1][side] == frame[side]
                visible = sum(frame[side][square] != "?" for square in origins)
                assert (len(options), len(options)-len(escapes), played not in escapes, visible, same) == (
                    row["options"], row["losing"], row["lost"], row["attackersVisible"], row["sameView"])
                counts["threats"] += 1
                if game["split"] == "held-out" and 0 < len(escapes) < len(options):
                    key = f"{'unchanged' if same else 'changed'}-{'visible' if visible else 'hidden'}"
                    strata[key]["opportunities"] += 1
                    strata[key]["missed"] += int(played not in escapes)
                if (game["id"], ply) == ("7im7xmik", 63):
                    piece = board.piece_at(next(iter(origins))).symbol()
                    examples.append(dict(game=game["id"], ply=ply, attackingPiece=piece, attack=frame["move"],
                                         escapes=escapes, reply=played, options=len(options)))
            board.push_uci(played)
    return dict(games=len(games), counts=dict(counts), heldOutVisibility=strata, examples=examples)


def verify_prediction(games, prediction):
    totals = defaultdict(Counter)
    for game in games:
        if game["split"] != "calibration":
            continue
        for row in game["events"]:
            if 0 < row["losing"] < row["options"]:
                level = 4*row["losing"] // row["options"]
                for group in ("all", row["sameView"]):
                    totals[level, group].update(n=1, wins=int(row["lost"]))
    losses = [[], []]
    for game in games:
        if game["split"] != "held-out":
            continue
        for row in game["events"]:
            if 0 < row["losing"] < row["options"]:
                level = 4*row["losing"] // row["options"]
                all_rows = totals[level, "all"]
                matching = totals[level, row["sameView"]]
                base = (all_rows["wins"]+1)/(all_rows["n"]+2)
                split = (8*base+matching["wins"])/(8+matching["n"])
                for out, p in zip(losses, (base, split)):
                    out.append((p-row["lost"])**2)
    scores = [math.fsum(values)/len(values) for values in losses]
    assert all(math.isclose(a, b, abs_tol=1e-12) for a,b in zip(scores, prediction["brier"]))
    return scores


def raw_points(plan, choices):
    output = ROOT / plan["output"]
    cases = {row["index"]: row for row in plan["cases"]}
    picks = {row["index"]: row for row in choices}
    scores = defaultdict(Counter)
    counts = defaultdict(Counter)
    for branch in plan["branches"]:
        case = cases[branch["case"]]
        result = read(output/f"branch-{branch['index']:03d}"/"game.json")
        assert result["status"] == "complete" and result["job"] == branch
        assert result["log"][0]["move"] == case["actions"][branch["action"]]
        picked = picks[branch["case"]]["choice"]
        winner = "1-0" if case["side"]=="white" else "0-1"
        assert result["result"] in ("1-0", "0-1", "1/2-1/2")
        points = 0.5 if result["result"] == "1/2-1/2" else float(result["result"]==winner)
        for name, action in zip(("release","difficulty","withView"), (0,*picked)):
            if action == branch["action"]:
                counts[branch["opponent"]][name] += 1
                scores[branch["opponent"]][name] += points
    assert all(n == 32 for group in counts.values() for n in group.values())
    return dict(games=len(plan["branches"]), points=scores, denominators=counts)


def main():
    with compute_slot("independent concealed-threat review"):
        plan = read(PLAN)
        out = ROOT/plan["output"]
        games = read(out/"games.json")
        arena = verify_arena(games, read(ROOT/plan["data"]))
        prediction = read(out/"prediction.json")
        assert arena["counts"]["threats"] == prediction["threats"]
        score = raw_points(read(ROOT/plan["paired"]), read(out/"choices.json"))
        paired = read(out/"paired.json")
        for name, values in paired["styles"].items():
            original = sum(values["original"])
            for expected, gain in zip(("release", "difficulty", "withView"), ([0], *values["gains"])):
                assert score["points"][name][expected] == original + sum(gain)
        report = dict(arena=arena, brier=verify_prediction(games, prediction), branchAudit=score,
                      hashes={p.name:sha(p) for p in (PLAN, Path(__file__), out/"games.json",
                              out/"prediction.json", out/"choices.json", out/"paired.json")})
        save(out/"audit.json",report)
        print(arena, score)


if __name__ == "__main__":
    main()

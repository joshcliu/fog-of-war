"""Measure how often an exact private material count admits bare-king planning."""
from collections import Counter
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import chess
from benchmarks.belief_value.data import read, save, sha
from benchmarks.compute_slot import compute_slot

PLAN = ROOT / "benchmarks/plans/local-bare-king-incidence-2026-11-14.json"


def count_game(views, decisions, color):
    enemies = 16
    counts = {}
    admitted = []
    our_pieces = "RQ" if color == "white" else "rq"
    for ply, action in sorted(decisions.items()):
        view = views[ply]
        counts[ply] = enemies
        if enemies == 1 and any(piece in view for piece in our_pieces):
            admitted.append(ply)
        src = chess.parse_square(action[:2])
        dst = chess.parse_square(action[2:4])
        origin, dest = view[src], view[dst]
        assert origin not in "-?" and (origin.isupper() == (color == "white"))
        assert dest != "?"
        if dest != "-":
            assert dest.isupper() != origin.isupper()
            enemies -= 1
        elif origin.lower() == "p" and action[0] != action[2]:
            enemies -= 1  # A legal pawn diagonal to an empty square is en passant.
        assert 1 <= enemies <= 16
    return counts, admitted


def audit(game, frames, color, views, decisions):
    counts, admitted = count_game(views, decisions, color)
    enemy_is_white = color == "black"
    for ply, inferred in counts.items():
        frame = frames[ply]
        assert frame[color] == views[ply]
        board = frame.get("board")
        if board is None:
            board = frame["fen"].split()[0]
        actual = sum(p.isalpha() and p.isupper() == enemy_is_white for p in board)
        if inferred != actual:
            raise ValueError((game, color, ply, inferred, actual))
    return dict(game=game, side=color, turns=len(counts), admitted=len(admitted),
                first=admitted[0] if admitted else None)


def score(row, result):
    row["result"] = result
    row["eventualWin"] = result == ("1-0" if row["side"] == "white" else "0-1")
    return row


def teacher_rows(folder):
    rows = []
    for spec in read(folder / "protocol.json")["games"]:
        if spec["split"] != "train":
            continue
        path = folder / f"game-{spec['index']:04d}"
        game = read(path / "referee.json")
        sealed = read(path / "result.json")
        for side in ["white", "black"]:
            private_file = path / (side + "-private.json")
            assert sha(private_file) == sealed["files"][private_file.name]
            private = read(private_file)
            if not any(d["teacher"] for d in private["decisions"].values()):
                continue
            moves = {int(p): m for p, m in private["ownMoves"].items()}
            for ply, move in moves.items():
                assert move == game["moves"][ply] and private["decisions"][str(ply)]["teacher"]
            row = audit(path.name, game["frames"], side, private["observations"], moves)
            rows.append(score(row, game["result"]))
    return rows


def population_rows(folders):
    rows = []
    for folder in map(Path, folders):
        path = ROOT / folder
        side = read(path / "spec.json")["color"]
        game = read(path / "replay.json")
        frames = game["frames"]
        offset = int(side == "black")
        moves = {p: frames[p + 1]["move"] for p in range(offset, len(frames) - 1, 2)}
        row = audit(path.parent.name, frames, side, [f[side] for f in frames], moves)
        rows.append(score(row, game["result"]))
    return rows


def summarize(rows):
    seen = [r for r in rows if r["admitted"]]
    return dict(games=len({r["game"] for r in rows}), turns=sum(r["turns"] for r in rows),
                admittedTurns=sum(r["admitted"] for r in seen), gamesWithTrigger=len({r["game"] for r in seen}),
                gamesWithTriggerAndNoWin=len({r["game"] for r in seen if not r["eventualWin"]}),
                outcomes=dict(Counter(r["result"] for r in seen)))


if __name__ == "__main__":
    with compute_slot("bare king incidence"):
        plan = read(PLAN)
        population = read(ROOT / plan["population"])
        rows = {"training": teacher_rows(ROOT / plan["corpus"]), "population": population_rows(population["gameFolders"])}
        totals = {k: summarize(v) for k, v in rows.items()}
        p = totals["population"]
        passed = p["gamesWithTrigger"] >= 4 and p["gamesWithTriggerAndNoWin"] >= 2
        save(ROOT / plan["output"], dict(plan=sha(PLAN), source=sha(Path(__file__)), summary=totals, passed=passed,
                                        populationManifest=sha(ROOT / plan["population"]),
                                        teacherManifest=sha(ROOT / plan["corpus"] / "protocol.json"), rows=rows))
        print(totals, passed)

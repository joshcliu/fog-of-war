"""Measure private evidence lost by a last-seen-square encoder in archived native games."""
from collections import Counter
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import chess
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha

TEACHER = ROOT / "results/sketch5-private-teacher-2026-11-14-v2"
OUTPUT = ROOT / "results/local-terminal-plan-transition-audit-2026-11-16-v1"


def hidden_capture(previous, current, white, last_own):
    """Called only across a single opposing move. Return a certain occupied square."""
    friendly = "PNBRQK" if white else "pnbrqk"
    lost = [sq for sq, symbol in enumerate(previous) if symbol in friendly and current[sq] not in friendly]
    if len(lost) != 1:
        return None
    sq = lost[0]
    if current[sq] != "?":
        return None
    if previous[sq].lower() == "p":
        # A just-double-pushed pawn could have been captured en passant, whose
        # landing square differs from its victim. Abstain on either possibility.
        if last_own is None:
            return None
        move = chess.Move.from_uci(last_own)
        if move.to_square == sq and abs(move.to_square - move.from_square) == 16:
            return None
    return sq


def annotate(stream):
    white = stream["side"] == "white"
    views = stream["observations"]
    moves = stream["ownMoves"]
    rows = []
    for ply_text in sorted(moves, key=int):
        ply = int(ply_text)
        assert (ply % 2 == 0) == white
        if ply == 0:
            continue
        square = hidden_capture(views[ply-1], views[ply], white, moves.get(str(ply-2)))
        if square is not None:
            rows.append(dict(ply=ply, square=chess.square_name(square), lastSeen=views[ply-1][square]))
    return rows, len(moves)


def qualify():
    for white, friend, pawn, pushed, ordinary in (
        (True, "B", "P", "d2d4", "d3d4"), (False, "b", "p", "d7d5", "d6d5")
    ):
        square = chess.Move.from_uci(pushed).to_square
        unknown = "?" * 64
        before = unknown[:square] + friend + unknown[square+1:]
        assert hidden_capture(before, unknown, white, None) == square
        before = before.replace(friend, pawn)
        assert hidden_capture(before, unknown, white, pushed) is None
        assert hidden_capture(before, unknown, white, ordinary) == square
        after = unknown[:square] + ("q" if white else "Q") + unknown[square+1:]
        assert hidden_capture(before, after, white, ordinary) is None


def cohort():
    plan = read(ROOT / "benchmarks/plans/sketch5-plan-execution-returns-2026-11-16-v1.json")
    reserved = {tuple(case["opening"]) for case in plan["cases"].values()}
    openings = {}
    for result in sorted(TEACHER.glob("game-*/result.json")):
        replay = read(result.parent / "referee.json")
        prefix = tuple(replay["moves"][:8])
        split = read(result)["spec"]["split"]
        openings.setdefault(prefix, []).append((result.parent, split))
    return sorted(family[0][0] for prefix, family in openings.items()
                  if len(prefix) == 8 and prefix not in reserved and {split for _, split in family} == {"validation"})


def main():
    qualify()
    games = cohort()
    assert games
    rows, digests = [], {}
    decisions = 0
    for folder in games:
        record = read(folder / "result.json")
        for side in ("white", "black"):
            path = folder / (side + "-private.json")
            digest = sha(path)
            assert digest == record["files"][path.name]
            digests[str(path.relative_to(ROOT))] = digest
            found, total = annotate(read(path))
            rows.extend(dict(game=folder.name, side=side, **row) for row in found)
            decisions += total
    manifest = OUTPUT / "private-claims.json"
    save(manifest, dict(study="Validate hidden occupancy immediately after an opponent captures an own piece",
                        selection="One game per eight-ply opening family exclusive to the native teacher validation split, excluding the 120 native plan openings. Outcomes play no role in selection.",
                        decisions=decisions, games=[d.name for d in games], digests=digests, claims=rows,
                        sourceSha256=sha(Path(__file__))))
    sealed = read(manifest)
    wrong = []
    by_piece = Counter()
    boards = {g.name:read(g / "referee.json")["frames"] for g in games}
    for row in sealed["claims"]:
        frame = boards[row["game"]][row["ply"]]
        assert frame[row["side"]][chess.parse_square(row["square"])] == "?"
        piece = chess.Board(frame["fen"]).piece_at(chess.parse_square(row["square"]))
        if piece is None or piece.color == (row["side"] == "white"):
            wrong.append(row)
        else:
            by_piece[piece.symbol().lower()] += 1
    summary = dict(games=len(games), decisions=decisions, uniqueAffectedGames=len({r["game"] for r in rows}),
                   occupancyClaims=len(rows), incorrect=len(wrong), auditOnlyTrueTypes=dict(by_piece),
                   claimsSha256=sha(manifest), mismatchExamples=wrong[:3])
    save(OUTPUT / "review.json", summary)
    print(summary)
    assert not wrong


if __name__ == "__main__":
    with compute_slot("audit private transitions on reserved opening families"):
        main()

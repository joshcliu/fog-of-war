"""Separate missing worlds, unsolved moves, and ties in the final RC2 decision."""
from collections import Counter
from pathlib import Path
import json
import math
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
from referee import FowBoard, fow_moves, observation
from benchmarks.checkpoint_rollouts.escape_support import exposed
from benchmarks.submission_composition.study import read, save
from benchmarks.compute_slot import compute_slot

COHORTS = (("sketch5-verified-escape-2026-11-14-rc2", "screen"),
           ("sketch5-verified-escape-roster-2026-11-14-rc2", "roster"))


def review(study, stage):
    audit = read(ROOT / f"results/king-escape-verified-rc2-{stage}-audit.json")
    for loss in audit["losses"]:
        folder = ROOT / "results" / study / loss["game"] / "game"
        frames = read(folder / "replay.json")["frames"]
        turn = loss["ply"]
        board = FowBoard()
        for frame in frames[1:turn+1]:
            board.push_uci(frame["move"])
        row, = [r for r in map(json.loads, (folder / "candidate.jsonl").read_text().splitlines()) if r["ply"] == turn]
        assert read(folder / "summary.json")["score"] == 0 and frames[turn+1]["move"] == row["move"]
        assert frames[turn]["white" if board.turn else "black"] == observation(board, board.turn)
        legal = {m.uci() for m in fow_moves(board)}
        chosen = row["move"]
        guard = row.get("kingGuard") or {}
        valid = guard.get("completed") and (guard["endpoint"], guard["digest"]) == (row["endpoint"],row["digest"])
        counts = {m:r for m,r in guard["counts"].items() if r[0] == guard["worlds"] and m in legal} if valid else {}
        values = {m:v for m,v in guard["values"].items() if math.isfinite(v) and m in counts} if valid else {}
        risk = counts.get(chosen)
        # Save the actual move menu and private aggregate risk ranking before scoring the realized board.
        alternatives = {m: (r[1], values.get(m)) for m,r in counts.items() if m != chosen}
        safe = set(loss["escapes"])
        assert all(m in legal and not exposed(board, m) for m in safe)
        assert exposed(board, chosen)
        valued_safe = set(values) & safe
        safe_counts = [alternatives[m][0] for m in valued_safe]
        if not safe:
            route = "all legal moves lose on realized board"
        elif not risk:
            route = "native scan unavailable for chosen move"
        elif not valued_safe:
            route = "native value missing for every realized escape"
        elif min(safe_counts) < risk[1]:
            route = "a valued lower-risk escape exists"
        elif min(safe_counts) == risk[1]:
            route = "best valued escape ties chosen risk"
        else:
            route = "all valued escapes have greater sampled risk"
        yield dict(study=study, game=loss["game"], ply=turn, releasedMove=chosen, source=row["source"],
                   route=route, truePlacementInRoots=any(f.split()[0]==board.board_fen() for f in row["roots"]),
                   rootCount=len(set(row["roots"])), beliefWorlds=row["currentWorlds"], chosenRiskCount=risk,
                   actualEscapes=len(safe), valuedEscapes=len(valued_safe), hidden=loss["attackerWasHidden"])


def main():
    rows = [r for study, stage in COHORTS for r in review(study,stage)]
    counts = Counter(r["route"] for r in rows)
    risk = [r for r in rows if r["chosenRiskCount"] is not None]
    report = dict(losses=len(rows), categories=counts, source=Counter(r["source"] for r in rows),
                  truePlacementInRoots=sum(r["truePlacementInRoots"] for r in rows),
                  positiveGuard=sum(r["chosenRiskCount"][1]>0 for r in risk), completedGuard=len(risk),
                  hiddenAttacker=sum(r["hidden"] for r in rows), rows=rows,
                  definition="Final decision that exposed the king. Realized escapes buy at least one ply. "
                  "Placement comparison excludes castling and en passant metadata and is a postgame diagnostic.")
    save(ROOT / "results/king-escape-rc2-loss-routes.json", report)
    print(json.dumps({k:v for k,v in report.items() if k not in ("rows","definition")}))


if __name__ == "__main__":
    with compute_slot("decompose final losses of verified escape against all three opponents"):
        main()

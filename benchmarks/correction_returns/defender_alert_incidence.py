"""Count how often a silent, escapable threat actually costs the selected bot."""
from collections import Counter
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
from referee import FowBoard, fow_moves, observation
from benchmarks.belief_value.data import read, save, sha
from benchmarks.compute_slot import compute_slot
from benchmarks.correction_returns.concealed_threats import attacked, losing_replies

PLAN = ROOT/"benchmarks/plans/local-defender-alert-incidence-2026-11-14.json"


def inspect(path, pinned):
    for name in ("candidate.jsonl","replay.json"):
        assert sha(path/name) == pinned[str((path/name).relative_to(ROOT))]
    replay = read(path/"replay.json")
    side = read(path/"spec.json")["color"]
    assert replay["id"].endswith("-"+side)
    decisions = {r["ply"]:r for r in map(json.loads, (path/"candidate.jsonl").read_text().splitlines())}
    frames = replay["frames"]
    board = FowBoard()
    counts = {"unchanged":Counter(), "changed":Counter()}
    misses = []
    for ply, frame in enumerate(frames[:-1]):
        move = frames[ply+1]["move"]
        if board.turn == (side=="white") and ply:
            private = frame[side]
            assert observation(board,board.turn) == private and decisions[ply]["move"] == move
            same = frames[ply-1][side] == private
            group = counts["unchanged" if same else "changed"]
            group["turns"] += 1
            if attacked(board, board.turn):
                group["threatened"] += 1
                n, lost = losing_replies(board)
                if 0 < len(lost) < n:
                    group["escapable"] += 1
                    if move in lost:
                        group["missed"] += 1
                        assert ply+2 == len(frames) and replay["reason"]=="King capturable"
                        assert replay["result"] == ("0-1" if side=="white" else "1-0")
                        if same:
                            roots = {tuple(f.split()[:4]): FowBoard(f) for f in decisions[ply]["roots"]}
                            legal = {m.uci() for m in fow_moves(board)}
                            risk = Counter()
                            for root in roots.values():
                                assert observation(root,root.turn)==private and root.turn==board.turn
                                assert {m.uci() for m in fow_moves(root)} == legal
                                risk.update(losing_replies(root)[1])
                            escapes = sorted(legal-lost)
                            misses.append(dict(ply=ply, chosen=move, roots=len(roots),
                                               chosenRisk=risk[move], realEscapes=escapes,
                                               lowerRiskEscapes=[m for m in escapes if risk[m]<risk[move]]))
        board.push_uci(move)
    return dict(game=replay["id"],side=side,counts=counts,misses=misses)


def main():
    with compute_slot("silent threat incidence in Fogitos population"):
        plan = read(PLAN)
        cohort = read(ROOT/plan["cohort"])
        out = ROOT/plan["outputs"]
        out.mkdir(exist_ok=False)
        games = [inspect(ROOT/p,cohort["hashes"]) for p in cohort["gameFolders"]]
        assert len(games) == len({g["game"] for g in games}) == 72
        totals = {key:sum((g["counts"][key] for g in games), Counter()) for key in ("unchanged","changed")}
        missed = sum(bool(g["misses"]) for g in games)
        available = sum(any(h["lowerRiskEscapes"] for h in g["misses"]) for g in games)
        save(out/"games.json",games)
        score = dict(counts=totals, missedGames=missed, recoverableInSample=available,
                     passed=missed>=3 and available>=2, games=len(games), 
                     gameSha256=sha(out/"games.json"), planSha256=sha(PLAN), sourceSha256=sha(Path(__file__)))
        save(out/"score.json",score)
        print(score)


if __name__ == "__main__":
    main()

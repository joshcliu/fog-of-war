"""Check whether the recorded alternative also forced a four-ply win on the game board."""
from collections import Counter

from benchmarks.misty_repetition.audit_private_proofs import ROOT, walk
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha
from referee import FowBoard, fow_moves, observation, outcome, position_key


def step(board, counts, move):
    board = board.copy(stack=False)
    board.push(move)
    counts = counts.copy()
    counts[position_key(board)] += 1
    return board, counts


def win_at_end(board, counts, win):
    terminal = outcome(board, counts)
    return terminal is not None and terminal[0] == win


def control_plan(board, counts, move):
    actor = board.turn
    win = "1-0" if actor else "0-1"
    after, counts = step(board, counts, board.parse_uci(move))
    plan = {"move": move, "replies": []}
    if outcome(after, counts):
        return plan if win_at_end(after, counts, win) else None
    first = observation(after, actor)
    options = {}
    for reply in fow_moves(after):
        now, ledger = step(after, counts, reply)
        if outcome(now, ledger):
            if win_at_end(now, ledger, win):
                continue
            return None
        key = (first, observation(now, actor))
        wins = set()
        for follow in fow_moves(now):
            third, visits = step(now, ledger, follow)
            if outcome(third, visits):
                good = win_at_end(third, visits, win)
            else:
                replies = fow_moves(third)
                good = bool(replies) and all(win_at_end(*step(third, visits, r), win) for r in replies)
            if good:
                wins.add(follow.uci())
        options[key] = wins if key not in options else options[key] & wins
        if not options[key]:
            return None
    plan["replies"] = [[a, b, min(moves)] for (a, b), moves in options.items()]
    return plan


def main():
    directory = ROOT / "results/local-one-hidden-king-proofs-2026-11-18-v1"
    roster = {s["id"]: s for s in read(directory / "roster.json")}
    comparisons = []
    for game in read(directory / "audit.json"):
        for row in game["cases"]:
            if "choice" not in row:
                continue
            source = roster[row["id"]]
            frames = read(ROOT / source["path"])["frames"]
            board = FowBoard()
            counts = Counter({position_key(board): 1})
            for f in frames[1:row["ply"] + 1]:
                board.push_uci(f["move"])
                counts[position_key(board)] += 1
            plan = control_plan(board, counts, row["native"])
            assert bool(plan) == row["recordedAlsoProven"]
            lines = walk(board, counts, board.turn, plan) if plan else []
            comparisons.append(dict(game=row["id"], ply=row["ply"], split=source["split"],
                                    recorded=row["native"], forcedWinOnActualBoard=bool(plan),
                                    actualPaths=lines))
    assert len(comparisons) == 4
    save(directory / "control-proof-review.json", dict(cases=comparisons, code=sha(__file__)))
    print([(r["game"], r["forcedWinOnActualBoard"]) for r in comparisons])


if __name__ == "__main__":
    with compute_slot("independent referee proof of recorded alternative moves"):
        main()

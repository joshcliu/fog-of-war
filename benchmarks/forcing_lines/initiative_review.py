"""Explain sealed attack choices against replay boards after the opportunity audit."""
from collections import Counter
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
import chess
from referee import FowBoard, fow_moves, observation, outcome, position_key
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha


def examples(plan):
    folder = ROOT / plan["output"]
    audit = read(folder / "playing-opportunity-audit.json")
    seals = read(folder / "sealed.json")
    report = []
    for change in audit["changes"]:
        index, ply = change["game"], change["ply"]
        source = folder / f"game-{index:03d}/decisions.json"
        assert sha(source) == seals[str(index)]
        row = next(r for r in read(source) if r["ply"] == ply)
        meta = plan["metadata"][index]
        replay_file = ROOT / meta["source"] / "replay.json"
        assert sha(replay_file) == plan["remoteHashes"][str(replay_file.relative_to(ROOT))]
        replay = read(replay_file)
        board = FowBoard()
        repetitions = Counter({position_key(board): 1})
        for frame in replay["frames"][1:ply + 1]:
            board.push_uci(frame["move"])
            repetitions[position_key(board)] += 1
        hero = board.turn
        king = board.king(not hero)
        visible = observation(board, hero)[king] != "?"
        assert hero == (meta["color"] == "white") and row["chosen"] == change["chosen"][0]
        assert row["move"] == replay["frames"][ply + 1]["move"]
        worlds = [FowBoard(fen) for fen in row["validationRoots"]]
        histogram = Counter(chess.square_name(w.king(not hero)) for w in worlds)
        truth_key = position_key(board)
        support = sum(position_key(w) == truth_key for w in worlds)
        board.push_uci(row["chosen"])
        gives_check = board.is_attacked_by(hero, king)
        repetitions[position_key(board)] += 1
        safe_replies = []
        for defense in fow_moves(board):
            board.push(defense)
            key = position_key(board)
            repetitions[key] += 1
            result = outcome(board, repetitions)
            if result is None or result[0] != ("1-0" if hero else "0-1"):
                safe_replies.append(defense.uci())
            repetitions[key] -= 1
            board.pop()
        report.append(dict(game=index, ply=ply, panel=meta["panel"], source=meta["source"],
                           side=meta["color"], opponent=meta["opponent"], gameResult=replay["result"],
                           move=row["move"], offered=row["commit"], proved=change["actualCommittedWin"],
                           winningWorlds=row["assessed"][0]["wins"], live=row["assessed"][0]["live"],
                           validationDraw=len(worlds), retainedWorlds=row["worlds"],
                           replayPositionInDraw=support, kingVisible=visible, king=chess.square_name(king),
                           enemyKings=dict(histogram), checksOnReplayBoard=gives_check,
                           repliesSurvivingFirstCheck=sorted(safe_replies)))
    missed = [r for r in audit["opportunities"] if r["panel"] == "transfer"]
    def won(r):
        return r["result"] == ("1-0" if plan["metadata"][r["game"]]["color"] == "white" else "0-1")
    return dict(changes=report, audit=sha(folder / "playing-opportunity-audit.json"),
                heldOutMisses=len(missed), heldOutMissesInEventualWins=sum(map(won, missed)),
                heldOutGamesWithMisses=len({r["game"] for r in missed}))


if __name__ == "__main__":
    plan = read(sys.argv[1])
    with compute_slot("audit hidden king locations in sealed attack choices"):
        result = examples(plan)
        target = ROOT / plan["output"] / "king-location-review.json"
        if target.exists():
            assert read(target) == result
        else:
            save(target, result)

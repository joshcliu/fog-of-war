"""Vary one unseen opponent move after fixing both private action proposals."""
from collections import Counter, defaultdict
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
import chess
from referee import FowBoard, fow_moves, observation, outcome, position_key
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha

PLAN = ROOT/"benchmarks/plans/local-survival-hidden-moves-2026-11-14.json"


def labels(board, reps, side, actions):
    result = []
    for move in actions:
        board.push(move)
        key = position_key(board)
        reps[key] += 1
        end = outcome(board,reps)
        result.append("live" if end is None else "draw" if end[0]=="1/2-1/2"
                      else "win" if (end[0]=="1-0")==side else "loss")
        reps[key] -= 1
        board.pop()
    return result


def analyze(row, pins):
    path = ROOT/row["folder"]/"replay.json"
    assert sha(path) == pins[str(path.relative_to(ROOT))]
    game = read(path)
    frames, ply, side = game["frames"], row["ply"], row["side"]=="white"
    board = FowBoard()
    reps = Counter({position_key(board):1})
    for i, frame in enumerate(frames[:ply]):
        if i:
            board.push_uci(frame["move"])
            reps[position_key(board)] += 1
        assert observation(board,side) == frame[row["side"]] and outcome(board,reps) is None
    assert board.turn != side
    actual = chess.Move.from_uci(frames[ply]["move"])
    want = frames[ply][row["side"]]
    actions = [chess.Move.from_uci(row[key]) for key in ("original","alternative")]
    board.push(actual)
    menu = set(fow_moves(board))
    assert observation(board,side) == want and all(a in menu for a in actions)
    board.pop()
    seen, evidence = set(), []
    # Keep actual move as the representative if another move transposes.
    for other in [actual, *(m for m in fow_moves(board) if m != actual)]:
        board.push(other)
        key = position_key(board)
        reps[key] += 1
        signature = (key, board.halfmove_clock)
        if (signature not in seen and observation(board,side) == want
                and outcome(board,reps) is None and set(fow_moves(board)) == menu):
            seen.add(signature)
            evidence.append(dict(lastMove=other.uci(), firstStep=labels(board,reps,side,actions)))
        reps[key] -= 1
        board.pop()
    assert evidence and evidence[0]["lastMove"]==actual.uci()
    patterns = Counter(tuple(e["firstStep"]) for e in evidence)
    saves = any(a=="loss" and b!="loss" for a,b in patterns)
    costs = any(a!="loss" and b=="loss" for a,b in patterns)
    tag = "oppositePreferences" if saves and costs else "onlyAlternativeSaves" if saves else (
        "onlyOriginalSaves" if costs else "sameImmediateSurvival")
    return dict(game=row["game"],group=row["group"],ply=ply,side=row["side"],choices=[m.uci() for m in actions],
                distinctPositions=len(seen),category=tag,worlds=evidence)


def main():
    plan = read(PLAN)
    input_path = ROOT/plan["input"]
    receipt = read(input_path.with_name("result.json"))
    assert sha(input_path)==receipt["artifactPins"][input_path.name]
    pins = read(input_path.with_name("replay-pins.json"))
    rows = [analyze(row,pins) for row in read(input_path)]
    groups = defaultdict(Counter)
    for r in rows:
        g = groups[r["group"]]
        g[r["category"]] += 1
        g["parents"] += 1
        g["worlds"] += r["distinctPositions"]
        g["ambiguousLastMove"] += int(r["distinctPositions"]>1)
    report = dict(groups=groups, cases=rows, sourceSha=sha(Path(__file__)), inputSha=sha(input_path), protocolSha=sha(PLAN))
    save(ROOT/plan["output"], report)
    print(dict(groups))


if __name__=="__main__":
    with compute_slot("stress private alternatives against all indistinguishable last moves"):
        main()

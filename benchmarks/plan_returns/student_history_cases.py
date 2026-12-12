"""Seal teacher inputs from positions reached by the frozen reward-trained player."""
from collections import Counter
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha
from referee import FowBoard, fow_moves, observation
from uniform_random import ObservationTracker

PLAN = ROOT / "benchmarks/plans/student-history-search-teacher-2026-11-16-v1.json"


def teacher_input(game, frames, ply):
    white = game["white"]
    side = "white" if white else "black"
    mover = int(not white)
    board = FowBoard()
    tracker = ObservationTracker(white)
    views, own = [], {}
    for i, frame in enumerate(frames[:ply + 1]):
        assert frame["ply"] == i
        for color, key in ((True, "white"), (False, "black")):
            assert observation(board, color) == frame[key]
        views.append(frame[side])
        tracker.observe(views[-1])
        if i == ply:
            break
        following = frames[i + 1]
        move = board.parse_uci(following["move"])
        assert move in fow_moves(board)
        turn = int(not board.turn)
        elapsed = frame["clocks"][turn] + 2. - following["clocks"][turn]
        assert 0 <= elapsed < frame["clocks"][turn]
        assert following["clocks"][1-turn] == frame["clocks"][1-turn]
        if board.turn == white:
            assert move in tracker.legal_moves()
            own[str(i)] = move.uci()
            tracker.record_move(move)
        board.push(move)
    assert board.turn == white and set(tracker.legal_moves()) == set(fow_moves(board))
    actual = frames[ply + 1]["move"]
    assert board.parse_uci(actual) in tracker.legal_moves()
    return dict(side=side, observations=views, ownMoves=own, clock=frames[ply]["clocks"][mover]), actual


def prepare():
    plan = read(PLAN)
    source = ROOT / plan["source"]
    output = ROOT / plan["output"]
    output.mkdir(exist_ok=False)
    games = read(source / "protocol.json")["games"]
    assert read(source / "result.json")["completed"] == len(games)
    counts = Counter()
    examples = []
    pins = {str(f.relative_to(ROOT)):sha(f) for f in (PLAN, Path(__file__).resolve(), source / "protocol.json",
            source / "result.json", ROOT / "vendor/mit-starter/referee.py", ROOT / "vendor/mit-starter/uniform_random.py")}
    for game in sorted(games, key=lambda g: g["id"]):
        if game["model"] != plan["player"] or game["opponent"] not in plan["collectionOpponents"]:
            continue
        folder = source / game["id"] / "game"
        replay = read(folder / "replay.json")
        audit = read(folder / "audit.json")
        assert not replay.get("failedSide") and audit["plies"] + 1 == len(replay["frames"])
        for f in (folder / "replay.json", folder / "audit.json"):
            pins[str(f.relative_to(ROOT))] = sha(f)
        phases = plan["pliesByPairModulo"]
        ply = phases[game["pair"] % len(phases)] + int(not game["white"])
        counts["scheduled"] += 1
        record = dict(game=game["id"], originSeed=game["seed"], opponent=game["opponent"],
                      side="white" if game["white"] else "black", ply=ply)
        examples.append(record)
        if ply >= audit["plies"]:
            record["reached"] = False
            counts["unreached"] += 1
            continue
        private, actual = teacher_input(game, replay["frames"], ply)
        path = output / f"teacher-input-{len(examples):03d}.json"
        save(path, private)
        counts[game["opponent"]] += 1
        counts[private["side"]] += 1
        record.update(reached=True, studentMove=actual, teacherInput=path.name, privateInputSha256=sha(path))
    assert counts["scheduled"] == 48 and all(x["opponent"] != plan["heldAside"] for x in examples)
    save(output / "cases.json", examples)
    save(output / "pins.json", pins)
    save(output / "review.json", dict(counts=counts, reached=sum(x["reached"] for x in examples),
          sourceSeedFamilies=len({x["originSeed"] for x in examples if x["reached"]}),
          caseSha256=sha(output/"cases.json"), teacherQueries=0))
    print(read(output / "review.json"))


if __name__ == "__main__":
    with compute_slot("seal private teaching inputs from student-visited positions"):
        prepare()

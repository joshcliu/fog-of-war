"""Compare the first private castling decision of leading players and the submitted v6 source."""
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import shutil
import os
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
import chess
import referee
from uniform_random import ObservationTracker
from benchmarks.compute_slot import compute_slot
from benchmarks.paper_clock.study import save, sha
from benchmarks.rc1_defense_hazard.elite_replay import predict, read

PLAN = ROOT / "benchmarks/plans/local-v6-elite-castling-2026-11-19.json"


def first_opportunity(frames, side):
    seat = int(side == "black")
    tracker = ObservationTracker(side == "white")
    home = chess.E8 if seat else chess.E1
    for index, frame in enumerate(frames[:32]):
        tracker.observe(frame[side])
        if index % 2 != seat or index + 1 == len(frames):
            continue
        moves = sorted(tracker.legal_moves(), key=chess.Move.uci)
        castles = [m.uci() for m in moves if m.from_square == home and
                   frame[side][home].lower() == "k" and abs(m.from_square - m.to_square) == 2]
        if castles:
            return index, castles, [m.uci() for m in moves]
        tracker.record_move(chess.Move.from_uci(frames[index + 1]["move"]))
    return None


def enroll(plan):
    teams = read(ROOT / plan["ranking"])["players"][:5]
    unique = {}
    for path in plan["manifests"]:
        manifest = read(ROOT / path)
        assert manifest["bothTop20"]
        for game in manifest["games"]:
            unique.setdefault(game["id"], game)
    groups = {}
    for team in teams:
        for side in ("white", "black"):
            ids = [g for g in unique.values() if g.get(side + "PlayerId", g.get(side)) == team["id"]]
            def ordering(game):
                return sha256(f"{plan['id']}/{team['id']}/{side}/{game['id']}".encode()).hexdigest()
            groups[(team["name"], team["activeVersion"], side)] = iter(sorted(ids, key=ordering))
    selected = []
    used_games, used_openings = set(), set()
    for _ in range(3):
        for (team, version, side), candidates in groups.items():
            for entry in candidates:
                if entry["id"] in used_games:
                    continue
                path = ROOT / entry["path"]
                game = read(path)
                if game[side + "Version"] != version or game["timeControl"] != {"baseSeconds": 180, "incrementSeconds": 2}:
                    continue
                assert game[side] == team
                opportunity = first_opportunity(game["frames"], side)
                if not opportunity or opportunity[0] < 8:
                    continue
                opening = " ".join(f["move"] for f in game["frames"][1:9])
                if opening in used_openings:
                    continue
                assert sha(path) == entry["sha256"]
                ply, castles, menu = opportunity
                seed = int(sha256(f"{plan['id']}/{entry['id']}/native".encode()).hexdigest()[:8], 16)
                selected.append(dict(id=entry["id"], path=entry["path"], sha256=entry["sha256"],
                                     team=team, version=version, side=side, opening=opening,
                                     ply=ply, castles=castles, menu=menu, seed=seed))
                used_games.add(entry["id"])
                used_openings.add(opening)
                break
    return selected


def grade(case, prediction):
    frames = read(ROOT / case["path"])["frames"]
    ply, side = case["ply"], case["side"]
    board = referee.FowBoard()
    for frame in frames[1:ply + 1]:
        board.push_uci(frame["move"])
    assert referee.observation(board, board.turn) == frames[ply][side]
    moves = referee.fow_moves(board)
    assert case["menu"] == sorted(m.uci() for m in moves)
    assert case["castles"] == sorted(m.uci() for m in moves if board.is_castling(m))
    historical = frames[ply + 1]["move"]
    row = dict(id=case["id"], team=case["team"], side=side, ply=ply, available=case["castles"])
    for role, choice in (("elite", historical), ("v6", prediction.get("choice"))):
        if choice is None:
            row["censored"] = prediction["censored"]
            continue
        move = board.parse_uci(choice)
        capture = board.is_capture(move)
        castle = board.is_castling(move)
        board.push(move)
        unsafe = board.is_attacked_by(board.turn, board.king(not board.turn))
        board.pop()
        row[role] = dict(move=choice, castle=castle, capture=capture, immediatelyUnsafe=unsafe)
    return row


def main():
    plan = read(PLAN)
    out = ROOT / "results" / plan["id"]
    # Confirm the RSS sampler can run before opening a native worker.
    subprocess.run(["ps", "-o", "rss=", "-p", str(os.getpid())], check=True, capture_output=True)
    out.mkdir(exist_ok=True)
    if list(out.glob("*.prediction.json")) or list(out.glob("*.stderr")):
        raise RuntimeError("Previous worker artifacts require review")
    cases = enroll(plan)
    if (out / "selected.json").exists():
        assert read(out / "selected.json") == cases
    else:
        save(out / "selected.json", cases)
    parent = ROOT / plan["workerStudy"]
    build = read(parent / "build.json")
    assert build["package"] == sha(ROOT / plan["package"]) == plan["packageSha256"]
    assert build["binary"] == sha(parent / "brain")
    assert build["stockfish"] == sha(ROOT / "reference/assets/stockfish14")
    assert build["script"] == sha(ROOT / "benchmarks/rc1_defense_hazard/elite_replay.py")
    if (out / "brain").exists():
        assert sha(out / "brain") == build["binary"]
    else:
        shutil.copy2(parent / "brain", out / "brain")
    with ThreadPoolExecutor(plan["lanes"]) as pool:
        predictions = list(pool.map(lambda case: predict(case, plan, out), cases))
    rows = [grade(c, p) for c, p in zip(cases, predictions, strict=True)]
    save(out / "games.json", rows)
    teams = defaultdict(Counter)
    for row in rows:
        if "censored" in row:
            continue
        counts = teams[row["team"]]
        counts["scored"] += 1
        comparison = (row["elite"]["castle"], row["v6"]["castle"])
        counts[{(True, False): "eliteOnly", (False, True): "v6Only",
                (True, True): "both", (False, False): "neither"}[comparison]] += 1
    total = sum(teams.values(), Counter())
    delta = total["eliteOnly"] - total["v6Only"]
    agree = sum((t["eliteOnly"] - t["v6Only"]) * delta > 0 for t in teams.values())
    passed = total["scored"] >= 20 and len(teams) >= 3 and abs(delta) >= 5 and agree >= 3
    result = dict(teams=teams, total=total, enrolled=len(cases), difference=delta,
                  agreeingTeams=agree, proceedToForks=passed, protocol=sha(PLAN),
                  selection=sha(out / "selected.json"), native=build["binary"], source=sha(Path(__file__)),
                  manifests={p:sha(ROOT / p) for p in plan["manifests"]}, ranking=sha(ROOT / plan["ranking"]))
    save(out / "summary.json", result)
    print(json.dumps(result))


if __name__ == "__main__":
    with compute_slot("Matched v6 and elite castling decisions"):
        main()

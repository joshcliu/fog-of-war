"""Review typed-search activity, terminal private observations, and paired game scores."""
from collections import Counter, defaultdict
from pathlib import Path
import json
import random
import statistics
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha
from benchmarks.checkpoint_rollouts.escape_support import exposed
from referee import FowBoard, fow_moves, observation

JOB = "sketch5-native-persistent-opponent-2026-11-16-v2"


def review():
    outer = ROOT / "results" / JOB
    games = outer / "games"
    plan = read(games / "protocol.json")
    summary = read(outer / "review.json")
    assert plan == read(outer / "frozen-match.json")
    assert read(games / "inputs-before.json") == read(games / "inputs-after.json")
    assert sha(ROOT / plan["archive"]) == summary["archiveSha256"]
    assert read(games / "startup-audit.json")["initializations"] == 104
    groups = defaultdict(Counter)
    pairs = defaultdict(lambda: defaultdict(list))
    turns = defaultdict(list)
    gallery = []
    for spec in plan["games"]:
        folder = games / spec["id"] / "game"
        outcome = read(folder / "summary.json")
        audit = read(folder / "audit.json")
        activation = read(folder / "typed-activation.json")
        assert audit["passed"] and not outcome["failure"] and activation["active"] > 0
        assert read(folder / "candidate.launch.json")["candidate"] == "Fogitos Persistent Opponent RC1"
        rows = {r["ply"]: r for r in map(json.loads, (folder / "candidate.jsonl").read_text().splitlines())}
        assert len(rows) == activation["decisions"] == audit["candidateDecisions"]
        replay = read(folder / "replay.json")
        key = spec["stage"] + "/" + spec["opponent"]
        color = spec["color"]
        points = {"1-0": float(color == "white"), "0-1": float(color == "black"), "1/2-1/2": .5}[replay["result"]]
        assert points == outcome["score"]
        groups[key].update(games=1, points=points, active=activation["active"], passes=activation["passes"],
                           empty=activation["empty"], decisions=activation["decisions"])
        if spec["stage"] == "population":
            pairs[key][spec["seed"]].append(points)
        board = FowBoard()
        own = []
        for before, after in zip(replay["frames"], replay["frames"][1:]):
            if board.turn == (color == "white"):
                row = rows.pop(before["ply"])
                assert observation(board, board.turn) == before[color]
                assert row["move"] == after["move"] and row["error"] is None
                passes = row["persistentOpponent"]["passes"]
                turns[key].append((row["decisionSeconds"], row["iterations"], passes))
                item = dict(ply=row["ply"], move=row["move"], source=row["source"],
                            worlds=row["currentWorlds"], passes=passes)
                if points == 0 and after is replay["frames"][-1]:
                    item["safeAlternativesWithHindsight"] = [m.uci() for m in fow_moves(board) if not exposed(board,m.uci())]
                own.append(item)
            board.push_uci(after["move"])
        assert not rows
        gallery.append(dict(id=spec["id"], result=outcome["result"], points=points, reason=outcome["reason"],
                            lastOwnDecisions=own[-3:], replay=sha(folder / "replay.json"), trace=sha(folder / "candidate.jsonl")))
    rng = random.Random(217116999)
    for key, stats in groups.items():
        stats["medianSeconds"] = statistics.median(t[0] for t in turns[key])
        stats["medianIterations"] = statistics.median(t[1] for t in turns[key])
        if key in pairs:
            assert len(pairs[key]) == 12 and all(len(points) == 2 for points in pairs[key].values())
            assert stats["points"] == summary["pointsOutOf24"][key.split("/")[1]]
            rates = [sum(points)/2 for points in pairs[key].values()]
            estimates = sorted(sum(rng.choices(rates, k=12))/12 for _ in range(20000))
            stats["pairedScore95"] = [estimates[499], estimates[19499]]
    target = ROOT / "results/local-native-persistent-opponent-game-review-2026-11-16-v1"
    target.mkdir(exist_ok=False)
    save(target / "positions.json", gallery)
    save(target / "review.json", dict(groups=groups, positionsHash=sha(target / "positions.json"),
                                      archive=summary["archiveSha256"], qualifies=summary["passedForFreshReleaseMatch"]))
    print(json.dumps(groups, indent=2))


if __name__ == "__main__":
    with compute_slot("independently review persistent-opponent whole games"):
        review()

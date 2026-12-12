"""Recount the frozen release's full population games in four completed checkpoint studies.

Run from any directory with Python 3. No games, inference or search are run.
The referee board is used only for retrospective material accounting.
"""
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STUDIES = [
    "sketch5-search-value-checkpoint-2026-11-16-rc1",
    "sketch5-live-belief-checkpoint-2026-11-16-rc1-package2",
    "sketch5-tactical-frontier-2026-11-16-rc1",
    "sketch5-threat-reply-2026-11-16-rc1",
]
PIECE_VALUE = dict(p=1, n=3, b=3, r=5, q=9, k=0)
ARCHIVE_HASH = "55b47361933f97323906b4242aed4f0ecff2d9b566791ee57a8a77670d2dc62d"
OUTPUT = ROOT / "results/local-checkpoint-retrospective-2026-11-18-v1.json"


def first(plies):
    return next(iter(plies), None)


def audit_game(spec_file, fingerprint):
    game = spec_file.parent
    def read(name):
        data = (game / name).read_bytes()
        fingerprint.update(str((game / name).relative_to(ROOT)).encode() + b"\0")
        fingerprint.update(hashlib.sha256(data).digest())
        return data

    spec = json.loads(read("spec.json"))
    summary = json.loads(read("summary.json"))
    replay = json.loads(read("replay.json"))
    audit = json.loads(read("audit.json"))
    launch = json.loads(read("candidate.launch.json"))
    rows = [json.loads(line) for line in read("candidate.jsonl").splitlines()]
    assert spec["arm"] == "release" and spec["stage"] == "population"
    assert all(summary[k] == spec[k] for k in spec)
    assert launch["candidate"] == "Fogitos v5 — combined correctness repair"
    assert audit["passed"] and summary["failure"] is None
    assert replay["timeControl"] == {"baseSeconds": 180, "incrementSeconds": 2}
    frames = replay["frames"]
    black = spec["color"] == "black"
    assert [r["ply"] for r in rows] == list(range(int(black), len(frames)-1, 2))
    assert len(frames) == summary["plies"] + 1 and replay["result"] == summary["result"]
    white_score = {"1-0": 1, "0-1": 0, "1/2-1/2": 0.5}[replay["result"]]
    score = 1 - white_score if black else white_score
    assert score == summary["score"]
    material = []
    for row in rows:
        ply = row["ply"]
        board = frames[ply]["board"]
        assert len(board) == 64 and frames[ply+1]["move"] == row["move"]
        assert isinstance(row["currentWorlds"], int) and row["currentWorlds"] >= 0
        white_margin = sum(PIECE_VALUE[c.lower()] * (1 if c.isupper() else -1)
                           for c in board if c != "-")
        material.append(-white_margin if black else white_margin)
    deficit = first(rows[i]["ply"] for i in range(len(rows)-1)
                    if material[i] <= -3 and material[i+1] <= -3)
    empty = first(r["ply"] for r in rows if r["currentWorlds"] == 0)
    emergency = first(r["ply"] for r in rows if r["source"] == "emergency")
    return {
        "id": spec["id"], "opponent": spec["opponent"], "color": spec["color"],
        "seed": spec["seed"], "score": score, "turns": len(rows),
        "materialBeforeOwnMove15": material[14] if len(rows) >= 15 else None,
        "materialFiveTurnsBeforeLast": material[-6] if len(rows) >= 6 else None,
        "source": str(game.relative_to(ROOT)), "deficitPly": deficit,
        "zeroWorldsPly": empty, "emergencyPly": emergency,
        "zeroWorldTurns": sum(r["currentWorlds"] == 0 for r in rows),
        "emergencyTurns": sum(r["source"] == "emergency" for r in rows),
    }


def summarize(games):
    deficit = [g for g in games if g["deficitPly"] is not None]
    empty = [g for g in games if g["zeroWorldsPly"] is not None]
    both = [g for g in empty if g["deficitPly"] is not None]
    landmarks = {}
    for key in ("materialBeforeOwnMove15", "materialFiveTurnsBeforeLast"):
        margins = [g[key] for g in games if g[key] is not None]
        landmarks[key] = {"eligible": len(margins), "downAtLeast3": sum(m <= -3 for m in margins),
                          "upAtLeast3": sum(m >= 3 for m in margins)}
    return {
        "games": len(games), "points": sum(g["score"] for g in games),
        "turns": sum(g["turns"] for g in games),
        "zeroWorldTurns": sum(g["zeroWorldTurns"] for g in games),
        "emergencyTurns": sum(g["emergencyTurns"] for g in games),
        "everEmergency": sum(g["emergencyPly"] is not None for g in games),
        "everZero": len(empty), "everDeficit": len(deficit),
        "deficitOnly": len(deficit) - len(both), "zeroOnly": len(empty) - len(both),
        "deficitFirst": sum(g["deficitPly"] < g["zeroWorldsPly"] for g in both),
        "zeroFirst": sum(g["zeroWorldsPly"] < g["deficitPly"] for g in both),
        "sameTurn": sum(g["zeroWorldsPly"] == g["deficitPly"] for g in both),
        "neither": len(games) - len(deficit) - len(empty) + len(both),
        "landmarks": landmarks,
    }


def main():
    archive = ROOT / "dist/fogitos-v5.zip"
    assert hashlib.sha256(archive.read_bytes()).hexdigest() == ARCHIVE_HASH
    groups = defaultdict(list)
    inputs = {}
    games = []
    for study in STUDIES:
        base = ROOT / "results" / study
        files = sorted((base / "release").glob("*population*/game/spec.json"))
        fingerprint = hashlib.sha256()
        rows = [audit_game(f, fingerprint) for f in files]
        assert Counter((r["opponent"], r["color"]) for r in rows) == {
            (o, c): 12 for o in ("auxiliary", "misty-opening") for c in ("white", "black")}
        assert all(n == 2 for n in Counter((r["seed"], r["opponent"]) for r in rows).values())
        games.extend(rows)
        inputs[study] = fingerprint.hexdigest()
    assert len({(g["seed"], g["color"]) for g in games}) == 192
    for g in games:
        outcome = {0: "loss", 0.5: "draw", 1: "win"}[g["score"]]
        for group in ("all", outcome, g["opponent"], g["opponent"] + "/" + outcome):
            groups[group].append(g)
    result = {"releaseSha256": ARCHIVE_HASH, "inputFingerprints": inputs,
              "byGroup": {k: summarize(v) for k, v in sorted(groups.items())}, "games": games}
    OUTPUT.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({k: result["byGroup"][k] for k in ("all", "win", "loss", "draw")}, indent=2))


if __name__ == "__main__":
    main()


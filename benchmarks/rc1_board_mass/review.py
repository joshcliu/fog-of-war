"""Recount each game, check source provenance and measure the solver intervention."""
from collections import Counter, defaultdict
import gzip
import hashlib
import json
import math
from pathlib import Path
import sys
from unittest.mock import patch
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.paper_clock.study import sha, stats
from benchmarks.rc1_board_mass.games import command
from benchmarks.rc1_recapture_policy.enroll import costly
from benchmarks.rc1_exchange_value.first_lead import balance, index
from benchmarks.rc1_population import review as population
from benchmarks.submission_composition.study import read, save

STUDY = "sketch5-rc1-board-mass-2026-11-19-v1"
REMOTE = ROOT / "results" / STUDY
OUTPUT = ROOT / "results/local-rc1-board-mass-review-2026-11-19-v1"


def expected(plan, role, seed, log):
    return [str(ROOT / plan["python"]) if value == sys.executable else value
            for value in command(plan, role, seed, log)]


def read_work(directory, side, candidate):
    with gzip.open(directory / (side + ".jsonl.gz"), "rt") as f:
        rows = [r for r in map(json.loads, f) if r.get("decisionSource", "search") == "search"]
    sources = Counter()
    for row in rows:
        assert bool(row.get("boardMass")) == candidate
        if candidate:
            assert 1 <= row["distinctMassBoards"] <= row["currentMassHistories"] == row["rootWorlds"]
            assert 0 <= row["newPositiveRoots"] <= row["currentMassHistories"]
            assert 0 <= row["restoredMassShare"] <= row["massVariation"] + 1e-8 <= .25000002
            assert math.isfinite(row["restoredMassShare"])
        sources["moves"] += 1
        sources["iterations"] += row["iterations"]
        sources["expansions"] += row["expansions"]
        sources["differentMass"] += row.get("massVariation", 0) > 1e-9
        sources["positiveRestored"] += row.get("newPositiveRoots", 0) > 0
        sources["variationSum"] += row.get("massVariation", 0)
        sources["restoredShareSum"] += row.get("restoredMassShare", 0)
    return sources


def costly_exchanges(directory, candidate_side):
    """Compare both entrants' early capture outcomes using the same material rule."""
    with gzip.open(directory / "replay.json.gz", "rt") as f:
        game = json.load(f)
    frames = game["frames"]
    rows = []
    for ply in range(min(46, len(frames)-2)):
        side = population.SIDES[ply % 2]
        turn = 1 + ply // 2
        move = frames[ply+1]["move"]
        if turn < 4 or not costly(frames[ply][side], move):
            continue
        reply = frames[ply+2]["move"]
        recaptured = reply[2:4] == move[2:4]
        end = ply+1
        while end+1 < len(frames) and frames[end+1]["move"][2:4] == move[2:4]:
            end += 1
        delta = (balance(frames[end]["board"]) - balance(frames[ply]["board"])) * (1 if ply%2==0 else -1)
        rows.append(dict(game=game["id"], role="candidate" if candidate_side==side else "opponent",
                         side=side, turn=turn, move=move, reply=reply, recaptured=recaptured,
                         hidden=recaptured and frames[ply][side][index(reply[:2])]=="?",
                         materialDelta=delta, line=[f["move"] for f in frames[ply+1:end+1]]))
    return rows


def audit():
    p = read(REMOTE / "protocol.json")
    assert p == read(ROOT / "benchmarks/plans" / (STUDY + ".json"))
    for f, digest in (p["hashes"] | p["remoteHashes"]).items():
        if f in p["hashes"] or (ROOT / f).is_file():
            assert sha(ROOT / f) == digest, f
    with ZipFile(ROOT / "dist/fogitos-deadline-reserve-rc1.zip") as z:
        assert hashlib.sha256(z.read("bin/stockfish14")).hexdigest() == p["remoteHashes"][p["stockfish"]]
    build = read(REMOTE / "build.json")
    assert sha(REMOTE / "brain") == build["binary"]
    assert all(sha(REMOTE / "sources" / f) == h for f, h in build["sources"].items())
    assert "passed" in build["contracts"]
    checks = read(REMOTE / "qualification.json")
    assert checks["parity"]["candidate"] == checks["parity"]["reserve"] and checks["deadline"]["resumedMove"]
    p["python"] = ".build/misty-system-allocator-v1/venv/bin/python"
    lanes = set(map(tuple, read(REMOTE / "allocation.json")["lanes"]))
    assert all(len(l) == 4 for l in lanes) and len(set().union(*lanes)) == len(lanes)*4
    rows = list(map(json.loads, (REMOTE / "completed.jsonl").read_text().splitlines()))
    assert len(rows) == len({(r["stage"], r["id"]) for r in rows}) == 52
    stages = defaultdict(list)
    exchanges = defaultdict(list)
    with patch.object(population, "command", expected):
        for row in rows:
            directory = REMOTE / row["stage"] / row["id"]
            assert read(directory / "game.json") == row
            game = population.audit_game(directory, p, lanes)
            assert all(game[k] == row[k] for k in ("points", "color", "opponent", "seed", "failedSide", "ok", "reason"))
            for s in population.SIDES:
                observed = read_work(directory, s, s == game["color"])
                for field, value in row["work"][s].items():
                    if field in ("variationSum", "restoredShareSum"):
                        assert math.isclose(value, observed[field], abs_tol=1e-12, rel_tol=1e-12)
                    else:
                        assert value == observed[field]
            game["work"] = row["work"][game["color"]]
            stages[row["stage"]].append(game)
            if row["stage"] == "match":
                exchanges[game["opponent"]].extend(costly_exchanges(directory, game["color"]))
    assert len(stages["safety"]) == 4 and all(not r["failedSide"] for r in stages["safety"])
    certified = read(REMOTE / "summary.json")
    panels = {}
    for opponent in ("frozen", "reserve"):
        group = [r for r in stages["match"] if r["opponent"] == opponent]
        assert {(r["seed"], r["color"]) for r in group} == {
            (s, c) for s in range(p["firstSeed"], p["firstSeed"] + 12) for c in population.SIDES}
        score = stats(group)
        assert score == certified["panels"][opponent]
        work = Counter()
        for game in group:
            work.update(game["work"])
        panels[opponent] = dict(**score, wdl=[sum(r["points"] == s for r in group) for s in (1,.5,0)],
            onBoardPoints=sum(r["points"] for r in group if not r["failedSide"]),
            candidateForfeits=sum(r["failedSide"] == r["color"] for r in group),
            failures=[r["id"] for r in group if r["failedSide"]],
            earlyCaptures={role:dict(offered=len([r for r in exchanges[opponent] if r["role"]==role]),
                recaptured=sum(r["recaptured"] for r in exchanges[opponent] if r["role"]==role),
                lostMaterial=sum(r["materialDelta"]<0 for r in exchanges[opponent] if r["role"]==role))
                for role in ("candidate","opponent")},
            sources=sum((Counter(r["sources"]) for r in group), Counter()), work=work)
    advance = all(p["points"] >= 15 and p["forfeits"] == 0 for p in panels.values())
    assert advance == certified["advance"]
    summary = dict(panels=panels, advance=advance, games=48, safety=4, lanes=len(lanes), binary=build["binary"])
    save(OUTPUT / "games.json", dict(stages))
    save(OUTPUT / "exchanges.json", dict(exchanges))
    save(OUTPUT / "summary.json", summary)
    print(json.dumps(summary))


if __name__ == "__main__":
    audit()

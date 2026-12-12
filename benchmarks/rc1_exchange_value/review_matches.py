"""Independently audit the exchange-value match and count actual trade opportunities."""
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
import gzip
import hashlib
import json
from pathlib import Path
import sys
from unittest.mock import patch
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.paper_clock.study import sha, stats
from benchmarks.rc1_exchange_value.games import command
from benchmarks.rc1_exchange_value.trades import analyze, summarize
from benchmarks.rc1_population import review as population
from benchmarks.submission_composition.study import read, save

STUDY = "sketch5-rc1-exchange-value-2026-11-19-v1"
REMOTE = ROOT / "results" / STUDY
OUTPUT = ROOT / "results/local-rc1-exchange-matches-review-2026-11-19-v1"


def expected(plan, role, seed, log):
    return [str(ROOT / plan["python"]) if value == sys.executable else value
            for value in command(plan, role, seed, log)]


def audit():
    p = read(REMOTE / "protocol.json")
    assert p == read(ROOT / "benchmarks/plans" / (STUDY + ".json"))
    for filename, digest in (p["hashes"] | p["remoteHashes"]).items():
        if filename in p["hashes"] or (ROOT / filename).exists():
            assert sha(ROOT / filename) == digest, filename
    with ZipFile(ROOT / "dist/fogitos-deadline-reserve-rc1.zip") as archive:
        assert hashlib.sha256(archive.read("bin/stockfish14")).hexdigest() == p["remoteHashes"][p["stockfish"]]
    build = read(REMOTE / "build.json")
    assert sha(REMOTE / "brain") == build["binary"]
    assert sha(ROOT / p["model"]) == build["model"]
    assert all(sha(REMOTE / "sources" / f) == h for f, h in build["sources"].items())
    checks = read(REMOTE / "qualification.json")
    assert checks["parity"]["candidate"] == checks["parity"]["reserve"]
    assert checks["deadline"]["resumedMove"]
    p["python"] = ".build/misty-system-allocator-v1/venv/bin/python"
    lanes = set(map(tuple, read(REMOTE / "allocation.json")["lanes"]))
    assert all(len(lane) == 4 for lane in lanes)
    assert len(set().union(*lanes)) == len(lanes) * 4
    rows = list(map(json.loads, (REMOTE / "completed.jsonl").read_text().splitlines()))
    assert len(rows) == len({(r["stage"],r["id"]) for r in rows}) == 52
    jobs = []
    games = defaultdict(list)
    with patch.object(population, "command", expected):
        for r in rows:
            d = REMOTE / r["stage"] / r["id"]
            assert read(d / "game.json") == r
            game = population.audit_game(d, p, lanes)
            assert all(game[k] == r[k] for k in ("points","color","opponent","seed","failedSide","reason","ok"))
            for side in population.SIDES:
                with gzip.open(d / (side + ".jsonl.gz"), "rt") as f:
                    moves = [m for m in map(json.loads, f) if m.get("decisionSource","search") == "search"]
                assert all(bool(m.get("exchangeValue")) == (side == game["color"]) for m in moves)
                totals = [m.get("exchangeLeavesTotal",0) for m in moves]
                assert totals == sorted(totals)
                assert r["work"][side] == dict(search=len(moves), iterations=sum(m["iterations"] for m in moves),
                                               changedLeaves=max(totals, default=0))
            game["work"] = r["work"]
            games[r["stage"]].append(game)
            if r["stage"] == "match":
                jobs.append((d / "replay.json.gz", population.SIDES, game["replay"]))
    assert len(games["safety"]) == 4 and all(not r["failedSide"] for r in games["safety"])
    with ProcessPoolExecutor(4) as pool:
        trades = [item for rows in pool.map(analyze, jobs) for item in rows]
    panels = {}
    certified = read(REMOTE / "summary.json")
    for opponent in ("reserve","frozen"):
        group = [r for r in games["match"] if r["opponent"] == opponent]
        assert {(g["seed"],g["color"]) for g in group} == {
            (s,c) for s in range(p["firstSeed"],p["firstSeed"]+12) for c in population.SIDES}
        score = stats(group)
        assert score == certified["panels"][opponent]
        on_board = [r for r in group if not r["failedSide"]]
        selected = [r for r in trades if any(r["game"] == g["id"] for g in group)]
        panels[opponent] = dict(**score, wdl=[sum(r["points"] == s for r in group) for s in (1,.5,0)],
            onBoardGames=len(on_board), onBoardPoints=sum(r["points"] for r in on_board),
            failures=[r["id"] for r in group if r["failedSide"]],
            candidateForfeits=sum(r["failedSide"] == r["color"] for r in group),
            candidateSources=sum((Counter(r["sources"]) for r in group),Counter()),
            changedLeaves=sum(r["work"][r["color"]]["changedLeaves"] for r in group),
            material={role:summarize([r for r in selected if r["role"] == role]) for role in ("candidate",opponent)})
    advance = all(v["points"] >= 15 and v["forfeits"] == 0 for v in panels.values())
    assert certified["advance"] == advance
    summary = dict(advance=advance, panels=panels, lanes=len(lanes), verifiedSafety=len(games["safety"]),
                   verifiedMatches=len(games["match"]), binary=build["binary"], model=build["model"])
    save(OUTPUT / "games.json", dict(games))
    save(OUTPUT / "trades.json", trades)
    save(OUTPUT / "summary.json", summary)
    print(json.dumps(summary))

if __name__ == "__main__":
    audit()

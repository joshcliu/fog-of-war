"""Recount a complete escape study, then reconstruct selected certificates from private play."""
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
import referee
from benchmarks.obscuro_transfer.study import audit_frames
from benchmarks.paper_clock.study import stats


def read(path):
    return json.loads(path.read_text())


def captures(board, action):
    board.push(board.parse_uci(action))
    try:
        if board.king(board.turn) is None:
            return []
        king = board.king(not board.turn)
        return sorted(m.uci() for m in board.generate_pseudo_legal_moves() if m.to_square == king)
    finally:
        board.pop()


def recount(directory, plan):
    spec = read(directory / "spec.json")
    receipt = read(directory / "receipt.json")
    score = read(directory / "score.json")
    side = spec["color"]
    seat = int(side == "black")
    commands = receipt["commands"]
    assert receipt["clock"] == [180, 2] and receipt["roles"][seat] == "candidate"
    for i, cmd in enumerate(commands):
        assert int(cmd[cmd.index("--seed") + 1]) == spec["seed"] + (i != seat) * 1000000
        assert cmd[cmd.index("--engine") + 1].endswith("/" + plan["stockfish"])
        if i == seat or spec["opponent"] == "reserve":
            binary = plan["output"] + "/brain" if i == seat else plan["reserveBrain"]
            assert cmd[cmd.index("--brain") + 1].endswith("/" + binary)
        else:
            assert cmd[0].endswith("/" + plan["original"])
    with gzip.open(directory / "replay.json.gz", "rt") as f:
        game = json.load(f)
    audit_frames(game, 10000)
    with gzip.open(directory / (side + ".jsonl.gz"), "rt") as f:
        trace = list(map(json.loads, f))
    board = referee.FowBoard()
    switches = []
    frames = game["frames"]
    own = frames[1+seat::2]
    assert len(own) - 1 <= len(trace) <= len(own) + int(game.get("failedSide") == side)
    assert all(row["move"] == frame["move"] for row, frame in zip(trace, own))
    for turn, frame in enumerate(frames[1:]):
        if turn % 2 == seat and turn // 2 < len(trace):
            row = trace[turn // 2]
            if row.get("escapeSwitched"):
                assert not row["overflowUpdates"] and row["positions"] == row["escapeVerifiedWorlds"]
                assert row["escapeWitness"] and row["decisionSource"] == "search"
                old = captures(board, row["escapeOriginal"])
                assert not captures(board, row["move"])
                switches.append(dict(ply=turn+1, original=row["escapeOriginal"], chosen=row["move"],
                                     worlds=row["positions"], replies=old))
        board.push(board.parse_uci(frame["move"]))
    result = game["result"]
    pts = 0.5 if result == "1/2-1/2" else float((result == "1-0") == (seat == 0))
    assert pts == score["points"] and len(switches) == len(score["switches"])
    assert all(bool(s["replies"]) == x["originalLostImmediately"] and s["ply"] == x["ply"]
               for s, x in zip(switches, score["switches"]))
    return dict(**spec, points=pts, failedSide=game.get("failedSide"), reason=game["reason"], ok=True,
                switches=switches, decisions=dict(Counter(t["decisionSource"] for t in trace)))


def reconstruct(probe, directory, row, switch):
    with gzip.open(directory / "replay.json.gz", "rt") as f:
        frames = json.load(f)["frames"][:switch["ply"]]
    side = row["color"]
    seat = int(side == "black")
    lines = [side]
    for turn, frame in enumerate(frames):
        lines.append("observe " + frame[side])
        if turn % 2 == seat:
            lines.append("update " + str(frame["clocks"][seat]))
            if turn + 1 < len(frames):
                lines.append("move " + frames[turn + 1]["move"])
    cmd = [str(probe), "--mode", "reference", "--paper-v2", "--capacity", "4000000",
           "--overflow-sample", "262144", "--seed", str(row["seed"]), "--worlds", "256",
           "--seconds", "1", "--probe", "transfer-replay"]
    data = subprocess.run(cmd, text=True, input="\n".join(lines + ["risks"]) + "\n",
                          capture_output=True, check=True)
    *updates, risks = map(json.loads, data.stdout.splitlines())
    assert updates[-1]["positions"] == switch["worlds"] and not any(u["overflow"] for u in updates)
    assert risks[switch["original"]] > 0 and risks[switch["chosen"]] == 0
    return dict(game=row["id"], **switch, originalExposedWorlds=risks[switch["original"]])


def main(study, dest):
    plan = read(study / "protocol.json")
    for name, digest in plan["remoteHashes"].items():
        if name == plan["stockfish"] and not (ROOT / name).exists():
            with ZipFile(ROOT / "dist/fogitos-deadline-reserve-rc1.zip") as package:
                data = package.read("bin/stockfish14")
        else:
            data = (ROOT / name).read_bytes()
        assert hashlib.sha256(data).hexdigest() == digest
    assert hashlib.sha256((study / "brain").read_bytes()).hexdigest() == read(study / "build.json")["candidate"]
    rows = [recount(path, plan) for path in sorted((study / "match").iterdir()) if path.is_dir()]
    panels = {}
    for opponent in ("reserve", "frozen"):
        panel = [r for r in rows if r["opponent"] == opponent]
        assert {(r["seed"], r["color"]) for r in panel} == {
            (seed, color) for seed in range(plan["firstSeed"], plan["firstSeed"] + plan["pairs"])
            for color in ("black", "white")}
        assert len(panel) == 2 * plan["pairs"]
        switched = [r for r in panel if r["switches"]]
        real = [r for r in switched if any(s["replies"] for s in r["switches"])]
        panels[opponent] = dict(**stats(panel), wdl=[sum(r["points"] == v for r in panel) for v in (1,.5,0)],
                                switchedGames=len(switched), switches=sum(len(r["switches"]) for r in panel),
                                actualDangers=sum(bool(s["replies"]) for r in panel for s in r["switches"]),
                                actualDangerGames=len(real), actualDangerPoints=sum(r["points"] for r in real))
    examples = sorted((r for r in rows if r["switches"]), key=lambda r:(r["seed"],r["color"],r["opponent"]))[:12]
    with TemporaryDirectory() as temp:
        probe = Path(temp) / "probe"
        native = ROOT / "results/sketch5-obscuro-transfer-2026-11-18-v1/source/native"
        subprocess.run(["c++", "-O3", "-std=c++17", "-pthread", native / "obscuro.cpp", "-o", probe], check=True)
        certificates = [reconstruct(probe, study / "match" / r["id"], r, r["switches"][0]) for r in examples]
    with dest.open("x") as f:
        json.dump(dict(panels=panels, certificates=certificates, games=rows), f, indent=2)
        f.write("\n")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))

"""Export causal two-seat trajectories from the cached top-20 arena snapshot."""
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
from referee import FowBoard, fow_moves, observation, outcome, position_key
from benchmarks.branch_iteration.private_dynamics_corpus import PARENTS, SIDES
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha

ARCHIVE = ROOT / "data/public-top20-2026-11-13-v3"
OUT = ROOT / "results/local-public-dynamics-corpus-2026-11-16-v1"


def opening(moves):
    return hashlib.sha256(" ".join(moves[:8]).encode()).hexdigest()


def excluded_openings():
    elite = read(ROOT / "results/local-elite-precedents-2026-11-16-v1/selection.json")
    threat = read(ROOT / "results/local-private-attack-map-2026-11-16-v1/split.json")
    earlier = read(ROOT / "results/sketch5-public-policy-foundation-2026-11-12-v1/inventory.json")
    reserved = {r["path"] for r in elite["positions"] + threat["test"]}
    reserved.update(r["path"] for r in earlier["games"] if r["split"] != "train")
    exclude = {opening([f["move"] for f in read(ROOT / path)["frames"][1:9]]) for path in reserved}
    for name in PARENTS:
        p = read(ROOT / "benchmarks/plans" / (name + ".json"))
        for c in p["cases"].values():
            prefix = read(ROOT / p["discovery"] / c["id"] / "prefix.json")
            exclude.add(opening([f["move"] for f in prefix]))
    return exclude


def trajectories(game):
    board = FowBoard()
    counts = Counter({position_key(board): 1})
    streams = {s: [] for s in SIDES}
    frames = game["frames"]
    for i, frame in enumerate(frames):
        views = {s: observation(board, s == "white") for s in SIDES}
        if frame["ply"] != i or any(frame[s] != views[s] for s in SIDES):
            raise ValueError("private observation mismatch")
        if i:
            mover = SIDES[(i - 1) % 2]
            for s in SIDES:
                streams[s].append([frame["move"] if s == mover else None, views[s]])
        end = outcome(board, counts)
        if i + 1 == len(frames):
            if end != (game["result"], game["reason"]):
                raise ValueError("terminal result mismatch")
        else:
            move = frames[i + 1]["move"]
            if end is not None or move not in {m.uci() for m in fow_moves(board)}:
                raise ValueError("illegal or post-terminal move")
            board.push_uci(move)
            counts[position_key(board)] += 1
    return streams


def export():
    if OUT.exists():
        raise FileExistsError(OUT)
    plan = read(ARCHIVE / "plan.json")
    manifest = read(ARCHIVE / "manifest.json")
    assert manifest["bothTop20"] and manifest["activeVersionsOnly"] and manifest["publicOnly"]
    assert sha(ARCHIVE / "plan.json") == manifest["planSha256"]
    assert sha(ARCHIVE / "leaderboard.json") == plan["leaderboardSha256"]
    teams = {t["id"]:t for t in plan["teams"]}
    excluded = excluded_openings()
    splits = ("train", "validation", "test")
    tallies = {s: Counter() for s in splits}
    groups = {s:set() for s in splits}
    dropped = Counter()
    invalid = []
    ids = set()
    with TemporaryDirectory(dir=OUT.parent) as tmp:
        folder = Path(tmp) / "data"
        folder.mkdir()
        prefixes = {s:dict(observations=[observation(FowBoard(), s == "white")],
                           side=s, ownMoves={}) for s in SIDES}
        save(folder / "private-prefixes.json", prefixes)
        with (folder / "private-trajectories.jsonl.gz").open("wb") as raw, gzip.GzipFile(
                filename="", fileobj=raw, mode="wb", mtime=0) as sink:
            for meta in manifest["games"]:
                for side in SIDES:
                    team = teams[meta[side+"PlayerId"]]
                    assert team["rank"] <= 20 and team["activeVersion"] == meta[side+"Version"]
                assert meta["id"] not in ids
                ids.add(meta["id"])
                if meta["plies"] < 8:
                    dropped["shortGame"] += 1
                    continue
                path = ROOT / meta["path"]
                assert sha(path) == meta["sha256"]
                game = read(path)
                assert all(game[k] == meta[k] for k in ("id","whitePlayerId","blackPlayerId","whiteVersion","blackVersion"))
                assert len(game["frames"]) == meta["plies"] + 1
                group = opening([f["move"] for f in game["frames"][1:9]])
                if group in excluded:
                    dropped["reservedOpening"] += 1
                    continue
                fold = int(group, 16) % 10
                split = "train" if fold < 8 else ("validation" if fold == 8 else "test")
                try:
                    events = trajectories(game)
                except ValueError as e:
                    invalid.append([game["id"], str(e)])
                    continue
                for side in SIDES:
                    points = .5 if game["result"] == "1/2-1/2" else float((game["result"] == "1-0") == (side == "white"))
                    row = dict(prefix=side, group=group, split=split, game=game["id"],
                               events=events[side], points=points)
                    sink.write((json.dumps(row,separators=(",",":"))+"\n").encode())
                groups[split].add(group)
                tallies[split].update(games=1, trajectories=2, plies=meta["plies"])
        assert sum(map(len,groups.values())) == len(set.union(*groups.values()))
        assert sum(v["games"] for v in tallies.values()) + sum(dropped.values()) + len(invalid) == len(ids)
        report = dict(archiveGames=len(ids), sourceManifestSha256=sha(ARCHIVE / "manifest.json"),
                      splits={s:dict(**tallies[s], openingFamilies=len(groups[s])) for s in splits},
                      excluded=dict(dropped), rejected=invalid, runnerSha256=sha(Path(__file__)),
                      trajectoriesSha256=sha(folder / "private-trajectories.jsonl.gz"),
                      prefixesSha256=sha(folder / "private-prefixes.json"))
        save(folder / "manifest.json", report)
        folder.rename(OUT)
        print(report["splits"], report["excluded"], "rejected",len(invalid))


if __name__ == "__main__":
    with compute_slot("build private trajectories from verified top-20 games"):
        export()

"""Build the version-qualified private-play corpus and separate public and RL cohorts."""

from collections import Counter, defaultdict
from contextlib import ExitStack
from hashlib import sha256
import argparse
import gzip
from io import TextIOWrapper
import json
import math
from pathlib import Path
import re

from quality_game_lineage import ROOT, SIDES, seats
from sketch5_game_inventory import MOVE, START, START_FEN, digest, read

INVENTORY = ROOT / "results/local-sketch5-game-inventory-2026-11-23"
SNAPSHOT = ROOT / "results/arena-greek-v34-mobility-2026-11-22/leaderboard.json"
DEFAULT = ROOT / "data/quality-games-2026-11-23"
PARTS = ("local-v4plus", "arena-top30-v4plus", "arena-top30-earlier", "other-rl")
RESULTS = {"1-0", "0-1", "1/2-1/2"}


def records(p):
    with gzip.open(p, "rt") as stream:
        yield from map(json.loads, stream)


def output_line(f, row):
    f.write(json.dumps(row, separators=(",", ":"), ensure_ascii=False) + "\n")


def ended_by_forfeit(row):
    reason = str(row.get("reason") or "").lower()
    return (
        bool(row.get("failedSide"))
        or "forfeit" in reason
        or reason
        in {
            "bot exited",
            "native worker exited",
            "bot stopped responding",
            "illegal move",
        }
    )


def normalize(g):
    frames = g["frames"]
    if len(frames) < 2:
        raise ValueError("empty replay")
    start = frames[0]
    if start.get("board") != START and start.get("fen", "").split(" ")[0] != START_FEN:
        raise ValueError("missing initial position")
    moves = g.get("moves") or [r["move"] for r in frames[1:]]
    if len(moves) != len(frames) - 1 or any(
        not isinstance(m, str) or not MOVE.fullmatch(m) for m in moves
    ):
        raise ValueError("move count or syntax")
    if any(
        f.get("ply") != i
        or (i and f.get("move", moves[i - 1]) != moves[i - 1])
        or any(len(f.get(s, "")) != 64 for s in SIDES)
        or not (len(f.get("board", "")) == 64 or f.get("fen"))
        or len(f.get("clocks", [])) != 2
        or any(not math.isfinite(v) for v in f["clocks"])
        for i, f in enumerate(frames)
    ):
        raise ValueError("frame history incomplete")
    outcome = g.get("outcome", g)
    result = outcome.get("result", "").replace("½-½", "1/2-1/2")
    if result not in RESULTS:
        raise ValueError("unscored")
    return dict(
        key=digest(moves),
        moves=moves,
        frames=frames,
        result=result,
        reason=outcome.get("reason"),
        failedSide=outcome.get("failedSide"),
        timeControl=g.get("timeControl"),
    )


def build(out):
    if out.exists() and any(out.iterdir()):
        raise FileExistsError(out)
    out.mkdir(parents=True, exist_ok=True)
    counts = defaultdict(Counter)
    totals = Counter()
    reasons = Counter()
    seen = {}
    excluded = Counter()
    registry = {}
    games = list(records(INVENTORY / "games.jsonl.gz"))
    known = {r["key"]: r for r in games}
    table = read(SNAPSHOT)["players"]
    ranks = {r["id"]: i for i, r in enumerate(table[:30], 1)}
    with ExitStack() as stack:

        def writer(name):
            stream = gzip.GzipFile(out / name, mode="wb", compresslevel=4, mtime=0)
            return stack.enter_context(TextIOWrapper(stream, encoding="utf-8"))

        writers = {part: writer(part + ".jsonl.gz") for part in PARTS}
        quarantine = writer("excluded-local.jsonl.gz")

        def add(part, row):
            k = row["key"]
            if k in seen:
                counts[part]["duplicateHistories"] += 1
                if seen[k][1] != row["result"]:
                    counts[part]["conflictingDuplicateOutcomes"] += 1
                return
            seen[k] = (part, row["result"])
            output_line(writers[part], row)
            counts[part]["games"] += 1
            counts[part]["plies"] += len(row["moves"])
            if row.get("forkOrigin"):
                counts[part]["forkContinuations"] += 1
            if ended_by_forfeit(row):
                counts[part]["forfeits"] += 1

        # Read all collected full public replays. ID and original played versions come from the replay.
        locations = set()
        for d in (ROOT / "data").glob("public-*"):
            locations.update((d / "replays").glob("*.json*"))
        locations.update((ROOT / "data/replays").glob("*.json*"))
        for d in (ROOT / "results").glob("arena-*"):
            locations.update((d / "replays").glob("*.json*"))
            for f in d.glob("*.json"):
                if re.fullmatch(r"[a-z0-9]{8}", f.stem):
                    locations.add(f)
        public = {}
        for f in sorted(locations):
            g = read(f)
            if not isinstance(g, dict) or not isinstance(g.get("frames"), list):
                continue
            ident = g.get("id")
            if not ident or ident in public:
                continue
            public[ident] = True
            if not all(g.get(s + "PlayerId") in ranks for s in SIDES):
                excluded["public outside snapshot top 30 or missing team ID"] += 1
                continue
            if any(type(g.get(s + "Version")) is not int for s in SIDES):
                excluded["public missing played version"] += 1
                continue
            try:
                row = normalize(g)
            except ValueError as e:
                excluded["public " + str(e)] += 1
                continue
            part = (
                "arena-top30-v4plus"
                if min(g[s + "Version"] for s in SIDES) >= 4
                else "arena-top30-earlier"
            )
            # Prefer a strictly eligible occurrence if distinct public games repeat a history.
            row.update(
                arenaId=ident,
                source=str(f.relative_to(ROOT)),
                createdAt=g.get("createdAt"),
                players={
                    s: dict(
                        name=g[s],
                        teamId=g[s + "PlayerId"],
                        version=g[s + "Version"],
                        rank=ranks[g[s + "PlayerId"]],
                    )
                    for s in SIDES
                },
            )
            if part == "arena-top30-earlier":
                public[ident] = (part, str(f.relative_to(ROOT)))
            else:
                add(part, row)
        # Combine canonical full replays with alternate copies and protocols, retaining one trajectory.
        locs = defaultdict(dict)
        for r in games:
            if r["sourceKind"] == "frames":
                locs[r["key"]][r["source"]] = ROOT / "results" / r["localFile"]
        for name in ("local", "local-extra", "sketch5", "sketch5-extra"):
            for r in records(INVENTORY / (name + ".jsonl.gz")):
                if r.get("type") != "frames":
                    continue
                k = r["key"]
                raw = r["path"]
                if raw in locs[k]:
                    continue
                normal = ROOT / "results" / raw
                cached = INVENTORY / "recovered" / raw
                if normal.is_file():
                    locs[k][raw] = normal
                elif cached.is_file():
                    locs[k][raw] = cached
        for key, sources in sorted(locs.items()):
            problems = set()
            for raw, f in sources.items():
                # These forks replay actual public opponents' opening moves before taking over both seats.
                if raw.split("/")[0] == "sketch5-v7-expert-choice-forks-2026-11-22-v1":
                    problems.add(
                        "public opponent supplied historical prefix before v7 takeover"
                    )
                    continue
                ident = seats(str(f.parent), raw.split("/")[0])
                if any(proof is None for proof, _ in ident):
                    problems.add("one or both seats lack verified release lineage")
                    continue
                g = read(f)
                try:
                    row = normalize(g)
                except (ValueError, KeyError, TypeError) as e:
                    problems.add("incomplete scored replay: " + str(e))
                    continue
                if row["key"] != key:
                    raise ValueError(f"Replay move digest changed: {f}")
                players = {}
                for s, (proof, actor) in zip(SIDES, ident):
                    version, evidence = proof
                    ref = sha256((str(version) + "|" + evidence).encode()).hexdigest()[
                        :20
                    ]
                    prev = registry.setdefault(
                        ref, dict(minimumVersion=version, evidence=evidence)
                    )
                    assert (
                        prev["minimumVersion"] == version
                        and prev["evidence"] == evidence
                    )
                    players[s] = dict(
                        name=g.get(s) or actor,
                        releaseLineageAtLeast=version,
                        evidenceId=ref,
                    )
                row.update(
                    source=str(f.relative_to(ROOT)),
                    study=raw.split("/")[0],
                    players=players,
                    forkOrigin=str(f.parent.relative_to(ROOT))
                    if "outcome" in g and "trace" in g
                    else None,
                )
                add("local-v4plus", row)
                break
            else:
                reasons.update(problems)
                output_line(
                    quarantine,
                    dict(key=key, sources=list(sources), why=sorted(problems)),
                )
        # Keep earlier public versions in a separate file; never displace a qualifying trajectory.
        for ident, data in public.items():
            if not isinstance(data, tuple):
                continue
            part, f = data
            g = read(ROOT / f)
            row = normalize(g)
            row.update(
                arenaId=ident,
                source=f,
                createdAt=g.get("createdAt"),
                players={
                    s: dict(
                        name=g[s],
                        teamId=g[s + "PlayerId"],
                        version=g[s + "Version"],
                        rank=ranks[g[s + "PlayerId"]],
                    )
                    for s in SIDES
                },
            )
            add(part, row)
        # RL locators are grouped by batch to read each packed training collection only once.
        rl = defaultdict(list)
        for r in games:
            if r["sourceKind"] == "rl":
                rl[r["localFile"]].append(r)
        for fname, entries in sorted(rl.items()):
            src = read(ROOT / "results" / fname)
            for r in entries:
                item = src["games"][r["gameIndex"]]
                moves = item["moves"]
                if digest(moves) != r["key"] or len(moves) != r["plies"]:
                    raise ValueError(fname)
                result, reason = item["terminal"]
                if result not in RESULTS:
                    raise ValueError((fname, result))
                add(
                    "other-rl",
                    dict(
                        key=r["key"],
                        moves=moves,
                        result=result,
                        reason=reason,
                        study=r["source"].split("/")[0],
                        source="results/" + fname,
                        gameIndex=r["gameIndex"],
                        learnerWhite=item.get(
                            "learnerWhite", item.get("candidateWhite")
                        ),
                        opponent=item.get("opponent", src.get("opponent")),
                        modelDigest=src.get("behaviorDigest", src.get("modelDigest")),
                        seed=r["seed"],
                    ),
                )
        totals.update(
            dict(
                inventoriedLocalHistories=len(known),
                localFullReplayHistories=len(locs),
                publicReplayIdsInspected=len(public),
                strictGames=counts["local-v4plus"]["games"]
                + counts["arena-top30-v4plus"]["games"],
                strictPlies=counts["local-v4plus"]["plies"]
                + counts["arena-top30-v4plus"]["plies"],
            )
        )
    (out / "lineage.json").write_text(
        json.dumps(registry, indent=2, sort_keys=True) + "\n"
    )
    manifest = dict(
        totals=totals,
        cohorts=counts,
        publicExclusions=excluded,
        localExclusions=reasons,
        leaderboard=str(SNAPSHOT.relative_to(ROOT)),
        leaderboardSHA256=sha256(SNAPSHOT.read_bytes()).hexdigest(),
        ranking=[
            dict(rank=i, id=r["id"], name=r["name"])
            for i, r in enumerate(table[:30], 1)
        ],
    )
    manifest["files"] = {
        p.name: dict(bytes=p.stat().st_size, sha256=sha256(p.read_bytes()).hexdigest())
        for p in sorted(out.iterdir())
        if p.is_file()
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(
        json.dumps(
            dict(
                totals=totals,
                cohorts=counts,
                publicExclusions=excluded,
                localExclusions=reasons,
            )
        )
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--output", type=Path, default=DEFAULT)
    build(cli.parse_args().output)

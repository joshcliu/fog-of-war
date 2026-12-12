"""Independently recount terminal points and align the first divergent move in paired games."""
from collections import Counter, defaultdict
import gzip
from hashlib import sha256
import json
from pathlib import Path

from benchmarks.greek_gift_model.qualify_opening import save

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "results/sketch5-v7-behavioral-entry-field-2026-11-22-v1"


def read(path):
    return json.loads(path.read_text())


def audit_game(folder, row):
    with gzip.open(folder / "replay.json.gz", "rt") as stream:
        replay = json.load(stream)
    seat = int(row["color"] == "black")
    assert row["id"] == replay["id"] and row["forfeit"] == replay.get("failedSide")
    assert replay["timeControl"] == {"baseSeconds": 180, "incrementSeconds": 2}
    points = {"1-0": float(seat == 0), "0-1": float(seat == 1), "1/2-1/2": .5}[replay["result"]]
    assert points == row["points"]
    accepted = replay["frames"][seat + 1::2]
    log = folder / (row["color"] + ".jsonl.gz")
    if log.exists():
        with gzip.open(log, "rt") as stream:
            trace = [json.loads(line) for line in stream][:len(accepted)]
    else:
        trace = []
    applied = []
    for event, frame in zip(trace, accepted):
        assert event["move"] == frame["move"]
        if event.get("entryApplied"):
            assert event["entryKey"] and row["arm"] == "weighted"
            applied.append(frame["ply"])
    assert len(applied) == row["applied"] and len(accepted) - len(trace) == row["missingTrace"]
    return {"moves": [f["move"] for f in replay["frames"][1:]], "applied": applied, "points": points,
            "ending": replay["reason"], "forfeit": row["forfeit"]}


def main():
    roster = {r["id"]: r for r in read(OUT / "match-roster.json")}
    records = [json.loads(line) for line in (OUT / "match-closed.jsonl").read_text().splitlines()]
    scores, cases, failures, errors = {}, defaultdict(dict), [], []
    for closed in records:
        if not closed["ok"]:
            errors.append(closed)
            continue
        row = closed["row"]
        gid = row["id"]
        folder = OUT / "match" / gid
        if not (folder / "audited.json").exists():
            continue  # A later incremental fetch will bring the replay.
        assert gid not in scores and read(folder / "audited.json") == row
        assert all(row[k] == v for k, v in roster[gid].items())
        game = audit_game(folder, row)
        scores[gid] = row["points"]
        if game["forfeit"]:
            failures.append(gid)
        cases[row["opponent"], row["seed"], row["color"]][row["arm"]] = game
    complete = []
    for (opponent, seed, color), games in sorted(cases.items()):
        if len(games) != 2:
            continue
        off, weighted = games["off"], games["weighted"]
        prefix = 0
        for a, b in zip(off["moves"], weighted["moves"]):
            if a != b:
                break
            prefix += 1
        diverged = prefix < min(len(off["moves"]), len(weighted["moves"]))
        ply = prefix + 1 if diverged else None
        first_active = next(iter(weighted["applied"]), None)
        same = off["moves"] == weighted["moves"]
        if not diverged:
            category = "same complete line" if same else "one replay ended on common prefix"
        elif first_active is None or ply < first_active:
            category = "moves differed before any reweighting"
        elif ply == first_active:
            category = "moves differed on first reweighting"
        else:
            category = "moves differed after first reweighting"
        complete.append(dict(opponent=opponent, seed=seed, color=color, prefix=prefix, firstApplied=first_active,
                    firstDifferentPly=ply, category=category, points=[off["points"], weighted["points"]],
                    moves=None if ply is None else [off["moves"][prefix], weighted["moves"][prefix]]))
    matched = {o: {"pairs": len(rows), "off": sum(r["points"][0] for r in rows),
                   "weighted": sum(r["points"][1] for r in rows)}
               for o in ("v7", "v4", "auxiliary") if (rows := [r for r in complete if r["opponent"] == o])}
    enabled = [g["weighted"] for g in cases.values() if "weighted" in g]
    source = json.dumps(scores, sort_keys=True).encode()
    report = dict(audited=len(scores), total=len(roster), paired=len(complete), matched=matched,
                  weightedGames=len(enabled), gamesWithIntervention=sum(bool(g["applied"]) for g in enabled),
                  interventions=sum(len(g["applied"]) for g in enabled),
                  firstDifferences=dict(Counter(r["category"] for r in complete)), errors=errors, forfeits=failures,
                  comparisons=complete)
    name = "paired-review-{}-{}.json".format(len(scores), sha256(source).hexdigest()[:10])
    save(OUT / name, report)
    print(name, json.dumps({k: v for k, v in report.items() if k != "comparisons"}))


if __name__ == "__main__":
    main()

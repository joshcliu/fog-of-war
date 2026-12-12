"""Count frozen RC1 positions where a private opening table could serve fresh RC2 games."""
from collections import Counter, defaultdict
from pathlib import Path
import json
import math
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha

TRAIN = "sketch5-king-escape-2026-11-14-rc1"
CHECK = ("sketch5-verified-escape-2026-11-14-rc2", "sketch5-verified-escape-roster-2026-11-14-rc2")


def table_key(row):
    snapshot = row.get("snapshot") or {}
    guard = row.get("kingGuard") or {}
    if (row["source"] != "search" or row["error"] or row["truncated"] or row["droppedContinuations"]
            or not guard.get("completed") or snapshot.get("coverage") != "exact"
            or (row["currentWorlds"], snapshot["size"], guard["worlds"], len(row["roots"])) != (1, 1, 1, 1)):
        return None
    endpoint = row["endpoint"], row["digest"]
    if any((info["endpoint"], info["digest"]) != endpoint for info in (snapshot, guard)):
        return None
    original = (row.get("kingEscape") or {}).get("original", row["move"])
    counts, values = guard["counts"], guard["values"]
    if counts.get(original) != [1, 0] or not math.isfinite(values.get(original, math.nan)):
        return None
    if not any(m != original and c == [1, 0] and math.isfinite(values.get(m, math.nan))
               and values[m] >= values[original] - .08 for m, c in counts.items()):
        return None
    return row["roots"][0]


def decisions(study):
    folder = ROOT / "results" / study
    plan = read(folder / "protocol.json")
    for game in plan["games"]:
        if game["stage"] != "population":
            continue
        target = folder / game["id"] / "game"
        assert read(target / "audit.json")["passed"] and not read(target / "summary.json")["failure"]
        with (target / "candidate.jsonl").open() as handle:
            for row in map(json.loads, handle):
                key = table_key(row)
                phase = "first six plies" if row["ply"] < 6 else "plies 6-11" if row["ply"] < 12 else "ply 12 and later"
                yield (game["id"], phase, row["ply"], key)


def main():
    train_keys = {key for _, _, _, key in decisions(TRAIN) if key is not None}
    active = read(ROOT / "results/local-before-fog-opening-table.json")["fen"]
    summary = defaultdict(Counter)
    turns = defaultdict(Counter)
    games = defaultdict(set)
    for study in CHECK:
        for game, phase, ply, key in decisions(study):
            counts = summary[phase]
            counts["turns"] += 1
            if key is None:
                continue
            counts["eligible"] += 1
            counts["previouslySeen"] += key in train_keys
            counts["registeredPosition"] += key == active and ply == 4
            turns[phase][key] += 1
            if key in train_keys:
                games[phase].add((study,game))
    for phase, counts in summary.items():
        counts["distinctPositions"] = len(turns[phase])
        counts["distinctPreviouslySeen"] = len(turns[phase].keys() & train_keys)
        counts["gamesWithMatchingPosition"] = len(games[phase])
    output = dict(sourceStudy=TRAIN, independentCohorts=CHECK, sourcePositions=len(train_keys),
                  summary=summary, matching="Exact FEN including clocks and castling. At least two eligible native actions. "
                  "This measures repeated positions only. It does not assert that another move is better.",
                  protocols={study: sha(ROOT / "results" / study / "protocol.json") for study in (TRAIN, *CHECK)})
    save(ROOT / "results/before-fog-opening-coverage.json", output)
    print(json.dumps(summary))


if __name__ == "__main__":
    with compute_slot("audit exact private opening table coverage across independent games"):
        main()

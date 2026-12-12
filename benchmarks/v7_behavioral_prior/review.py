"""Reconstruct the private lookup keys and check every applied probability in sealed logs."""
from collections import defaultdict
import hashlib
import json
from pathlib import Path
from statistics import mean


ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "results/local-v7-behavioral-entry-2026-11-22-v1"


def read(path):
    return json.loads(path.read_text())


def summarize(rows):
    by_game = defaultdict(list)
    for row in rows:
        by_game[row["game"]].append(row["gain"])
    return {"games": len(by_game), "decisions": len(rows),
            "privateKeys": len({r["key"] for r in rows}),
            "changedMoves": sum(r["changed"] for r in rows),
            "meanGameLogGain": mean(mean(group) for group in by_game.values()) if rows else None}


def main():
    table = defaultdict(dict)
    for line in (OUT / "table.tsv").read_text().splitlines():
        key, board, prob = line.split("\t")
        assert board not in table[key]
        table[key][board] = float(prob)
    result = read(OUT / "result.json")
    details = {(r["game"], r["ply"]): r for r in result["details"]}
    seen = set()
    comparisons = 0
    worst = 0.
    for game, digest in read(OUT / "sealed.json").items():
        folder = OUT / "decisions" / game
        log = folder / "predictions.json"
        assert hashlib.sha256(log.read_bytes()).hexdigest() == digest
        wire = read(folder / "wire.json")
        predictions = read(log)
        key = wire["side"][0]
        for turn, native, active in zip(wire["packets"], predictions["off"], predictions["weighted"], strict=True):
            if turn["ack"] != "-":
                key += "|a:" + turn["ack"]
            key += "".join("|o:" + view for view in turn["view"])
            key_hash = hashlib.sha256(key.encode()).hexdigest()
            row_key = (game, turn["ply"])
            assert key_hash == turn["keyHash"]
            if not active.get("entryApplied"):
                assert row_key not in details
                continue
            info = details[row_key]
            seen.add(row_key)
            assert info["key"] == key_hash and info["changed"] == (active["choice"] != native["choice"])
            posterior = {b: (float(p), float(q)) for b, p, q in
                         (line.split() for line in active["entryPosterior"].splitlines())}
            assert posterior.keys() == table[key].keys()
            for board, (before, after) in posterior.items():
                error = abs(after - (before + table[key][board]) / 2)
                worst = max(worst, error)
                assert error < 1e-8, (row_key, board, error)
                comparisons += 1
            assert posterior[info["truth"]] == (info["nativeMass"], info["blendedMass"])
    assert seen == details.keys()
    rows = list(details.values())
    report = {"placementsVerified": comparisons, "maxProbabilityError": worst,
              "all": summarize(rows), "firstBlackMove": summarize([r for r in rows if r["ply"] == 1]),
              "afterFirstBlackMove": summarize([r for r in rows if r["ply"] > 1]),
              "byColor": {c: summarize([r for r in rows if r["side"] == c]) for c in ("white", "black")},
              "interpretation": "Overlapping histories and openings limit independent sample size. The first Black move occurs on the same unseen opening key across these games. Descriptive audit only."}
    (OUT / "independent-review.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report))


if __name__ == "__main__":
    main()

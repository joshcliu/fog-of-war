"""Locate the first decision changed by the fitted weights in each paired validation game."""
import gzip
import json
from pathlib import Path
import sys


def read_game(study, spec):
    directory = study / spec["id"]
    with gzip.open(directory / "game.json.gz", "rt") as stream:
        replay = json.load(stream)
    result = json.loads((directory / "result.json").read_text())
    return replay, result["points"]


def compare(study):
    plan = json.loads((study / "protocol.json").read_text())
    pairs = {}
    for spec in plan["validation"]:
        pairs.setdefault((spec["seed"], spec["side"]), {})[spec["arm"]] = spec
    records = []
    for (seed, seat), arms in sorted(pairs.items()):
        prior, base_points = read_game(study, arms["initial"])
        fitted, fitted_points = read_game(study, arms["trained"])
        record = dict(seed=seed, seat=seat, priorPoints=base_points, fittedPoints=fitted_points)
        for ply, (a, b) in enumerate(zip(prior["trace"], fitted["trace"])):
            if a["move"] == b["move"]:
                continue
            view = ("white", "black")[seat]
            assert all(prior["frames"][i][view] == fitted["frames"][i][view] for i in range(ply + 1))
            attributed = (
                ply % 2 == seat and "responseDepartDraw" in a and "responseDepartDraw" in b
                and all(a[key] == b[key] for key in (
                    "responseDepartDraw", "responseAltDraw", "sparringNative", "sparringFeatures"))
                and a["responseDepartDraw"] < 0.25
                and min(a["responseLeftProbability"], b["responseLeftProbability"])
                <= a["responseAltDraw"] < max(a["responseLeftProbability"], b["responseLeftProbability"])
            )
            record["firstChange"] = dict(
                ply=ply + 1, prior=a["move"], fitted=b["move"], attributableToWeights=attributed,
                native=a.get("sparringNative"), priorLeft=a.get("responseLeftProbability"),
                fittedLeft=b.get("responseLeftProbability"), draw=a.get("responseAltDraw"))
            break
        else:
            record["identicalTrajectory"] = (len(prior["trace"]) == len(fitted["trace"])
                                              and prior["outcome"] == fitted["outcome"])
        records.append(record)
    return dict(pairs=records, identical=sum(r.get("identicalTrajectory", False) for r in records),
                firstChangesFromWeights=sum(r.get("firstChange", {}).get("attributableToWeights", False)
                                            for r in records),
                rawPointsDelta=sum(r["fittedPoints"] - r["priorPoints"] for r in records))


if __name__ == "__main__":
    study = Path(sys.argv[1])
    if not (study / "summary.json").exists():
        raise SystemExit("Wait for all validation games and their scoring audit")
    print(json.dumps(compare(study), indent=2))

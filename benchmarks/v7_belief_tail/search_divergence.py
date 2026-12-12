"""Compare same-seat decisions up to the first different move in archived opening pairs."""

from collections import Counter
import gzip
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
RESULTS = ROOT / "results"


def read_json(path):
    with (gzip.open if path.suffix == ".gz" else open)(path, "rt") as source:
        return json.load(source)


def load_leg(folder, budget_counts):
    spec = read_json(folder / "spec.json")
    frames = read_json(folder / "replay.json.gz")["frames"]
    receipt = read_json(folder / "receipt.json")
    assert receipt["clock"] == [180, 2]
    assert receipt["opening"] == spec["opening"] == [f["move"] for f in frames[1:5]]
    logs = {}
    commands = []
    for index, side in enumerate(("white", "black")):
        command = receipt["commands"][index].copy()
        command[command.index("--metrics") + 1] = "<seat log>"
        assert int(command[command.index("--seed") + 1]) == spec[side + "Seed"]
        commands.append(command)
        with gzip.open(folder / (side + ".jsonl.gz"), "rt") as src:
            logs[side] = list(map(json.loads, src))
        for row, frame in zip(logs[side], frames[1 + index :: 2]):
            assert row["move"] == frame["move"]
            if row["decisionSource"] == "search":
                # brain.cpp supplies min(1, max(.01, (bank - elapsed - .5) / 2)).
                budget_counts["searched"] += 1
                budget_counts["fullOneSecondTarget"] += row["bank"] - row["beliefSeconds"] >= 2.5
    return spec, frames, logs, commands


def compare(study, arm):
    match = RESULTS / study / "match"
    budget_counts = Counter()
    first_difference = Counter()
    matching_fields = Counter()
    shared = free = pairs = matched_to_end = 0
    max_belief_seconds = max_overflows = 0
    example = None
    for white_leg in sorted(match.glob(f"v7-*-{arm}-white")):
        other_leg = white_leg.with_name(white_leg.name.removesuffix("-white") + "-black")
        a, b = [load_leg(folder, budget_counts) for folder in (white_leg, other_leg)]
        for key in ("opening", "seed", "whiteSeed", "blackSeed"):
            assert a[0][key] == b[0][key]
        if arm == "ordinary":
            assert a[3] == b[3]
            for command in a[3]:
                assert command[command.index("--brain") + 1].endswith(
                    "/sketch5-v6-tactical-sampler-games-2026-11-21-v1/brain"
                )
        pairs += 1
        for ply in range(1, min(len(a[1]), len(b[1]))):
            side = "white" if ply % 2 else "black"
            for key in ("board", "white", "black", "move"):
                assert a[1][ply - 1][key] == b[1][ply - 1][key]
            rows = [leg[2][side][(ply - 1) // 2] for leg in (a, b)]
            shared += 1
            free += ply > len(a[0]["opening"])
            for key in ("positions", "overflowUpdates", "decisionSource"):
                matching_fields[key] += rows[0][key] == rows[1][key]
            max_overflows = max(max_overflows, *(r["overflowUpdates"] for r in rows))
            max_belief_seconds = max(max_belief_seconds, *(r["beliefSeconds"] for r in rows))
            if rows[0]["move"] != rows[1]["move"]:
                first_difference[ply] += 1
                if a[0]["seed"] == 3210300002:
                    fields = ("move", "positions", "rootWorlds", "beliefSeconds", "bank",
                              "iterations", "expansions")
                    example = {"seed": a[0]["seed"], "ply": ply, "side": side,
                               "opening": a[0]["opening"], "legs": {
                                   leg[0]["id"]: {k: row[k] for k in fields}
                                   for leg, row in zip((a, b), rows)}}
                break
        else:
            matched_to_end += 1
    assert pairs and sum(first_difference.values()) + matched_to_end == pairs
    result = dict(study=study, arm=arm, pairs=pairs, sharedDecisionsIncludingFirstDifference=shared,
                  sharedUnforcedDecisions=free, matchingFields=matching_fields,
                  maxBeliefSecondsThroughFirstDifference=max_belief_seconds,
                  maxOverflowUpdatesThroughFirstDifference=max_overflows,
                  firstDifferentPly=dict(sorted(first_difference.items())),
                  identicalMovesToShorterGameEnd=matched_to_end, fullGamesBudget=budget_counts)
    if example:
        result["example"] = example
    return result


if __name__ == "__main__":
    data = {
        "fasterVsFrozen": compare("sketch5-v7-exact-belief-200-2026-11-23-v1", "challenger"),
        "frozenVsItself": compare("sketch5-v7-hidden-reply-field-2026-11-23-v1", "ordinary"),
    }
    print(json.dumps(data, indent=2))

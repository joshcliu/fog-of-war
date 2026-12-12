"""Check paired terminal scores against the archived game and both private views."""
from collections import Counter
import gzip
import json
from pathlib import Path
from statistics import median
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.obscuro_transfer.study import audit_frames


def read_replay(path):
    with gzip.open(path, "rt") as stream:
        return json.load(stream)


def review(directory):
    plan = json.loads((directory / "protocol.json").read_text())
    original = read_replay(ROOT / plan["archive"] / "replay.json.gz")["frames"]
    prefix = 2 * (plan["turn"] - 1)
    scores = []
    lengths = {action: [] for action in plan["moves"]}
    next_moves = {action: Counter() for action in plan["moves"]}
    probes = set()
    failures = 0
    for index, seed in enumerate(plan["futureSeeds"]):
        folder = directory / str(index)
        endpoint = json.loads((folder / "endpoint.json").read_text())
        pair = json.loads((folder / "pair.json").read_text())
        assert endpoint["seed"] == seed
        first, second = (pair[m] for m in plan["moves"])
        assert first["probes"] == second["probes"]
        assert first["startClocks"] == second["startClocks"] == endpoint["clocks"]
        assert tuple(first["probes"]) not in probes
        probes.add(tuple(first["probes"]))
        for a, b in zip(first["snapshot"], second["snapshot"], strict=True):
            assert (a["seq"], a["workers"]) == (b["seq"], b["workers"])
        points = []
        for action in plan["moves"]:
            replay = read_replay(folder / (action + ".json.gz"))
            frames = replay["frames"]
            assert frames[:prefix + 1] == original[:prefix + 1]
            assert frames[prefix + 1]["move"] == action
            assert frames[prefix + 1]["clocks"] == original[prefix + 1]["clocks"]
            assert replay["outcome"] == pair[action]["outcome"]
            audit_frames(dict(frames=frames, **replay["outcome"]), 800)
            result = replay["outcome"]
            failures += int(bool(result["failedSide"]))
            points.append({"1-0": 1, "0-1": 0, "1/2-1/2": .5}[result["result"]])
            remaining = len(frames) - prefix - 2
            assert remaining == pair[action]["plies"]
            lengths[action].append(remaining)
            if remaining:
                next_moves[action][frames[prefix + 2]["move"]] += 1
        scores.append(points)
    return dict(pairs=len(scores), pointsByPair=scores, forfeits=failures,
                followingPlies=lengths, medianFollowingPlies={m: median(v) for m, v in lengths.items()},
                firstReplies=next_moves)


if __name__ == "__main__":
    print(json.dumps(review(Path(sys.argv[1])), indent=2))

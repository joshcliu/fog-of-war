"""Count gains and regressions by paired start in an independently audited panel."""
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path
import sys


def compare(review, study):
    groups = defaultdict(dict)
    changes = defaultdict(Counter)
    diverged = Counter()
    for row in review["games"]:
        g = groups[(row["opponent"], row["seed"], row["color"])]
        assert row["arm"] not in g and row["ok"]
        g[row["arm"]] = row
    for (_, _, side), pair in groups.items():
        rc, base = pair["reserve"], pair["frozen"]
        delta = rc["points"] - base["points"]
        source = "v5Forfeited" if base["failedSide"] == side else "v5Completed"
        for group in ["all", source]:
            changes[group]["better" if delta > 0 else "worse" if delta < 0 else "equal"] += 1
            changes[group]["pointGain"] += delta
        frames = []
        for r in (rc, base):
            with gzip.open(study/"match"/r["id"]/"replay.json.gz", "rt") as f:
                frames.append(json.load(f)["frames"])
        first = next((i for i, (x, y) in enumerate(zip(*frames)) if x["move"] != y["move"]), None)
        if first is None:
            diverged["identicalThroughCommonPrefix"] += 1
            continue
        mover = "white" if first % 2 else "black"
        if mover != side:
            diverged["opponentFirst"] += 1
            continue
        with gzip.open(study/"match"/rc["id"]/(side+".jsonl.gz"), "rt") as f:
            records = list(map(json.loads, f))
        index = (first-1)//2
        if index >= len(records):
            diverged["focalUnlogged"] += 1
            continue
        row = records[index]
        assert row["move"] == frames[0][first]["move"]
        key = row.get("decisionSource", "unknown")
        overflow = "afterOverflow" if row.get("overflowUpdates") else "beforeOverflow"
        diverged["focal/" + key + "/" + overflow] += 1
    assert len(groups) == 72 and sum(diverged.values()) == 72
    return dict(pairs=len(groups), scoreChanges=changes, firstDifferentMove=diverged)


if __name__ == "__main__":
    audit, study = map(Path, sys.argv[1:])
    print(json.dumps(compare(json.loads(audit.read_text()), study), indent=2))

"""Prepare a bounded, private-only roster of positions for offline opening search."""
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import sys

from benchmarks.v6_opening_search_memory.private_history_coverage import TRAIN, TEST, records


def write(path, value):
    with path.open("x") as stream:
        json.dump(value, stream, indent=2)
        stream.write("\n")


def run(output):
    metadata, counts = {}, Counter()

    def record(side, turn, key, parent, segment):
        if turn > 12:
            return
        node = dict(side=side, turn=turn, parent=parent, segment=segment)
        if key in metadata:
            assert metadata[key] == node
        else:
            metadata[key] = node
        counts[key] += 1

    train_seeds = {seed for seed, _ in records(TRAIN, record)}
    ordered = sorted(counts, key=lambda k: (-counts[k], metadata[k]["turn"], k))
    selected = ordered[:64]
    nodes = {}
    full = {}
    for k in selected:
        node = metadata[k]
        parent = node["parent"]
        prefix = full[parent] if parent else node["side"]
        full[k] = prefix + "".join(node["segment"])
        assert hashlib.sha256(full[k].encode("ascii")).hexdigest() == k
        nodes[k] = dict(**node, trainingVisits=counts[k])
    # Seal the chosen nodes before reading the evaluation cohorts.
    output.mkdir(exist_ok=False)
    roster = output / "private-prefixes.json"
    write(roster, dict(trainingCohorts=TRAIN, maxTurn=12, nodes=nodes))
    digest = hashlib.sha256(roster.read_bytes()).hexdigest()
    table = defaultdict(Counter)
    seen = Counter()
    for seed, decisions in records(TEST):
        assert seed not in train_seeds
        for turn, key, seconds in decisions:
            if turn > 12:
                continue
            band = f"{1 + (turn-1)//4 * 4}-{4 + (turn-1)//4 * 4}"
            table[band].update(decisions=1, hits=key in nodes, searchSeconds=seconds,
                               secondsOnHit=seconds if key in nodes else 0.)
            if key in nodes:
                seen[key] += 1
    assert digest == hashlib.sha256(roster.read_bytes()).hexdigest()
    result = dict(rosterSha256=digest, selected=len(nodes), heldOutNodesHit=len(seen),
                  bytes=roster.stat().st_size, testCohorts=TEST, byOwnTurn=table)
    write(output / "coverage.json", result)
    print(json.dumps(result))


if __name__ == "__main__":
    run(Path(sys.argv[1]))

"""Measure which registered second-turn suggestions the shared first move can reach."""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.private_openings.observable import (
    DESIGN, OpeningTree, compute_slot, corpus, digest, evaluate, read, roots, save, sha,
)


def measure(tree, changed, reference, counts, menus):
    positions = roots(tree, reference, counts, menus)
    report = {}
    for side, name in enumerate(("white", "black")):
        coverage = switches = bit_gain = 0.0
        moves = []
        for (ply, key), worlds in positions.items():
            if ply != 2 + side:
                continue
            eligible = []
            for node, weight in worlds:
                first_view, suffix = node.histories[side].split(b"M", 1)
                first_move = suffix.split(b";", 1)[0].decode()
                first_key = digest(first_view)
                assert changed[first_key] == reference[first_key]
                if first_move == reference[first_key]["move"]:
                    eligible.append((node, weight))
            if not eligible:
                continue
            assert len(eligible) == len(worlds)
            mass = sum(w for _, w in eligible)
            coverage += mass
            previous, new = reference[key]["move"], changed[key]["move"]
            if previous == new:
                continue
            before = evaluate(tree, eligible, previous, side, counts)
            after = evaluate(tree, eligible, new, side, counts)
            gain = before["bits"] - after["bits"]
            switches += mass
            bit_gain += mass * gain
            moves.append(dict(key=key, reference=previous, information=new, probability=mass,
                              bitsGainedWhenVisited=gain))
        assert 0 <= switches <= coverage <= 1.000000001
        report[name] = dict(coveredSecondTurns=coverage, differentSecondTurns=switches,
                            bitsGainedPerSecondTurn=bit_gain, differences=moves)
    return report


if __name__ == "__main__":
    with compute_slot("opening reach under frozen first actions"):
        plan = read(DESIGN)
        folder = ROOT/"results"/plan["id"]
        seal = read(folder/"seal.json")
        learned = folder/"player.json"
        ref = folder/"reference.json"
        binary = folder/"opening-children.so"
        assert (sha(learned), sha(ref), sha(binary)) == (seal["player"], seal["reference"], seal["binary"])
        tree = OpeningTree(binary)
        result = {}
        for law in ("uniform", "validation"):
            counts, menus = corpus("validation")[:2] if law == "validation" else ({}, {})
            result[law] = measure(tree, read(learned), read(ref), counts, menus)
        save(folder/"on-policy-reach.json", dict(laws=result, seal=sha(folder/"seal.json"), script=sha(Path(__file__))))
        print(json.dumps({law: {s: {k: v for k, v in row.items() if k != "differences"}
                                     for s, row in sides.items()} for law, sides in result.items()}))

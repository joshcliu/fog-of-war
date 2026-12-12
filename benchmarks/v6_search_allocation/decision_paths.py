"""Describe the first point of divergence in matched played continuations."""

import argparse
from collections import Counter
import json
from pathlib import Path

from benchmarks.v6_search_allocation.repeat_signal import tag


def read(path):
    return json.loads(path.read_bytes())


def compare(root):
    counts = {mode: Counter() for mode in ("repeat", "leader", "challenger")}
    quartets = 0
    for spec_path in sorted(root.glob("terminal-*/spec.json")):
        origin = spec_path.parent
        for future in range(4):
            files = {mode: origin / (tag(future, mode) + ".json")
                     for mode in ("native", *counts)}
            if not all(f.is_file() and f.with_suffix(".json.gz").is_file() for f in files.values()):
                continue
            arms = {mode: read(f) for mode, f in files.items()}
            quartets += 1
            for mode, table in counts.items():
                a, b = arms["native"], arms[mode]
                if not all(x.get("futureStreamsSynchronized", False) for x in (a,b)):
                    table["unavailable or unsynchronized"] += 1
                    continue
                x, y = a["tailMoves"], b["tailMoves"]
                if not x or not y:
                    table["missing focal action"] += 1
                elif x[0] != y[0]:
                    table["different focal action"] += 1
                elif min(len(x),len(y)) < 2:
                    table["same focal action, early ending"] += 1
                elif x[1] != y[1]:
                    table["same focal action, different reply"] += 1
                elif min(len(x),len(y)) < 3:
                    table["same focal action and reply, early ending"] += 1
                elif x[2] != y[2]:
                    table["same focal action and reply, different next action"] += 1
                else:
                    table["all three actions agree"] += 1
    assert all(sum(table.values()) == quartets for table in counts.values())
    return dict(completeQuartets=quartets, counts=counts,
                scope="Whole-arm games with measured clocks. Common choices are selected after the intervention. Variation includes clock and search noise. Each position can contribute up to four futures.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory",type=Path)
    parser.add_argument("output",type=Path)
    args = parser.parse_args()
    report = compare(args.directory)
    with args.output.open("x") as output:
        json.dump(report, output, indent=2)
        output.write("\n")
    print(json.dumps(report["counts"]))

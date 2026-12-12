"""Describe completion and operational failures by opponent without unpairing search arms."""

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import gzip
import hashlib
import json
from pathlib import Path

from benchmarks.v6_live_forks.study import points
from benchmarks.v6_search_allocation.repeat_signal import tag


def audit(directory):
    reasons = Counter()
    outcomes = {}
    failures = []
    groups = defaultdict(list)
    modes = ("native", "repeat", "leader", "challenger")
    for spec_path in sorted(directory.glob("terminal-*/spec.json")):
        spec = json.loads(spec_path.read_bytes())
        origin = spec_path.parent
        for future in range(4):
            quartet = {}
            for mode in modes:
                name = tag(future, mode)
                record = origin / (name + ".json")
                replay = origin / (name + ".json.gz")
                if not record.is_file() or not replay.is_file():
                    continue
                arm = json.loads(record.read_bytes())
                outcome = arm["outcome"]
                assert arm["tag"] == name
                reasons[outcome["reason"]] += 1
                outcomes[str(record.relative_to(directory))] = outcome
                quartet[mode] = points(outcome, spec["side"])
                failed = outcome.get("failedSide")
                if failed:
                    seat = int(failed == "black")
                    with gzip.open(replay, "rt") as stream:
                        game = json.load(stream)
                    assert game["outcome"] == outcome
                    failures.append(dict(origin=spec["id"], future=future, mode=mode,
                        role="focal-v6" if seat == spec["side"] else spec["opponent"],
                        bank=game["endClocks"][seat], reason=outcome["reason"]))
            if len(quartet) == len(modes):
                groups[spec["opponent"]].append(quartet)
    # A quartet always contains all arms for the same starting seat and future.
    panels = {}
    for opponent, rows in groups.items():
        panels[opponent] = dict(matchedFutures=len(rows),
            points={mode:sum(row[mode] for row in rows) for mode in modes})
    return dict(asOf=datetime.now(timezone.utc).isoformat(), completed=len(outcomes),
        reasons=dict(reasons), completeQuartetsByOpponent=panels, failures=failures,
        outcomesSha256=hashlib.sha256(json.dumps(outcomes,sort_keys=True).encode()).hexdigest(),
        completeStudy=(directory/"signal.json").exists(),
        scope="Descriptive matched points. Publication order and missing futures can bias partial panels. The registered opening-level test includes every assigned origin and failure.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory",type=Path)
    parser.add_argument("output",type=Path)
    args = parser.parse_args()
    report = audit(args.directory)
    with args.output.open("x") as stream:
        json.dump(report,stream,indent=2)
        stream.write("\n")
    print(report["completed"],report["completeQuartetsByOpponent"])

"""Size v6 helper checkpoints at the previously registered game enrollment boundary."""
import gzip
import hashlib
import json
from pathlib import Path
from statistics import median
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from benchmarks.compute_slot import compute_slot
from benchmarks.v6_provisional_search.enrollment_review import PANELS, review
from benchmarks.v6_provisional_search.admission import trace

FORMAT_HEADER = 56
BOARD_BYTES = 96
MIB = 1024 * 1024
RESULT = ROOT / "results/local-v6-checkpoint-sizing-2026-11-21-v1.json"
LAYOUT = ROOT / "benchmarks/v6_checkpoint_handoff/anchor.hpp"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def checkpoint_size(boards, turn, side, frames):
    """Reconstruct the serialized private event lengths through completed turn."""
    offset = int(side == "black")
    last = 2 * (turn - 1) + offset
    # The native log stores every private observation through this turn, and
    # the player's actual moves through its preceding turn (possibly promotions).
    views = sum(len(frame[side].encode("ascii")) + 3 for frame in frames[:last + 1])
    own_actions = sum(len(frames[i + 1]["move"].encode("ascii")) + 3
                      for i in range(offset, last, 2))
    return FORMAT_HEADER + boards * BOARD_BYTES + views + own_actions


def main():
    panels = dict(PANELS)
    for key in ("entry-chance", "common-action"):
        panels[key] = (f"sketch5-v6-{key}-2026-11-21-v1", "match-fixtures.json", 100)
    output = {"layoutSHA256": sha(LAYOUT), "sourceSHA256": sha(Path(__file__)),
              "metric": "serialized checkpoint bytes including private events, excluding worker RSS",
              "cases": [], "panels": {}}
    for label, (name, roster, count) in panels.items():
        root = ROOT / "results" / name
        specs = json.loads((root / roster).read_bytes())
        assert len({s["id"] for s in specs}) == count
        cases = []
        for spec in specs:
            folder = root / "match" / spec["id"]
            case = review(folder, spec)
            if case["entry"] is None:
                continue
            entry, side = case["entry"], case["side"]
            prev = trace(folder, side)[entry - 1]
            frames = json.loads(gzip.decompress((folder / "replay.json.gz").read_bytes()))["frames"]
            n = prev["positions"]
            assert n >= 262144 and prev["decisionSource"] == "search"
            cases.append({"game": case["id"], "side": side, "turn": entry,
                          "boards": n, "bytes": checkpoint_size(n, entry - 1, side, frames),
                          "laterDeadline": any(t >= entry and s == "deadline" for t, s in case["standby"])})
        output["cases"].extend(dict(panel=label, **case) for case in cases)
        sizes = [c["bytes"] for c in cases]
        output["panels"][label] = {"games": count, "enrolled": len(cases),
                                    "rosterSHA256": sha(root / roster),
                                    "fit64MiB": sum(n <= 64 * MIB for n in sizes),
                                    "laterDeadline": sum(c["laterDeadline"] for c in cases),
                                    "medianBytes": median(sizes) if sizes else None,
                                    "maxBytes": max(sizes, default=None)}
    with RESULT.open("x") as dest:
        json.dump(output, dest, indent=2)
        dest.write("\n")
    print(json.dumps(output["panels"]))


if __name__ == "__main__":
    with compute_slot("Archived helper checkpoint size survey"):
        main()

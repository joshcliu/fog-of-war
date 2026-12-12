"""Measure whether the losing player's own search roots represented the final king threat."""
import json
from collections import defaultdict
from pathlib import Path
from statistics import median
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.leaf_learning.closed_review import final_decision
from benchmarks.search_value_checkpoint.study import metrics
from benchmarks.submission_composition.study import read, save


def review(output):
    plan = read(output / "protocol.json")
    assert read(output / "review.json")["failures"] == 0
    losses = defaultdict(list)
    for spec in plan["games"]:
        if spec["stage"] != "population":
            continue
        game = output / spec["arm"] / spec["id"] / "game"
        result = read(game / "summary.json")
        assert result["failure"] is None and read(game / "audit.json")["passed"]
        if result["score"] != 0:
            continue
        if result["reason"] != "King capturable":
            raise ValueError(f"Review the termination of {spec['id']} separately")
        last = metrics(game / "candidate.jsonl")[-1]
        position = final_decision(spec, read(game / "replay.json")["frames"], last)
        losses[f"{spec['arm']}/{spec['opponent']}"].append(position)
    panels = {}
    for panel, cases in losses.items():
        panels[panel] = dict(losses=len(cases), emptyBeliefs=sum(c["worlds"] == 0 for c in cases),
                             anyCompatibleRootWarned=sum(c["playedDangerDraws"] > 0 for c in cases),
                             anyImmediatelySafeAlternative=sum(bool(c["safeAlternatives"]) for c in cases),
                             aheadInMaterial=sum(c["materialLeadBefore"] > 0 for c in cases),
                             medianMaterialLead=median(c["materialLeadBefore"] for c in cases))
    result = dict(panels=panels, losses=losses)
    target = output / "population-losses.json"
    if target.exists():
        assert read(target) == result
    else:
        save(target, result)
    print(json.dumps(panels))


if __name__ == "__main__":
    with compute_slot("inspect terminal decisions across checkpoint opponents"):
        review(Path(sys.argv[1]))

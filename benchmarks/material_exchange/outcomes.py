"""Review material after the paired move interventions using postgame referee records."""
import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
import chess
from referee import FowBoard
from benchmarks.compute_slot import compute_slot
from benchmarks.leaf_learning.closed_review import material
from benchmarks.submission_composition.study import read, save, sha

HORIZONS = (2, 6, 12)


def describe(plan):
    root = ROOT / plan["output"]
    verified = read(root / "independent-review.json")
    assert verified["games"] == len(plan["jobs"])
    branches = defaultdict(dict)
    for job in plan["jobs"]:
        case = plan["cases"][str(job["parent"])]
        folder = root / f"branch-{job['index']:04d}"
        result = read(folder / "result.json")
        prefix = read(ROOT / plan["discovery"] / case["id"] / "prefix.json")
        board = FowBoard()
        for ply in prefix:
            board.push_uci(ply["move"])
        pov = case["side"] == "white"
        assert board.turn == pov
        initial = material(board, pov)
        log = [json.loads(line) for line in (folder / "moves.jsonl").read_text().splitlines()]
        assert len(log) == result["plies"] and log[0]["move"] == case["actions"][job["action"]]
        trajectory = []
        for step in log[:max(HORIZONS)]:
            board.push(chess.Move.from_uci(step["move"]))
            trajectory.append(material(board, pov) - initial)
        points = {"1-0": float(pov), "0-1": float(not pov), "1/2-1/2": 0.5}[result["result"]]
        key = (case["index"], job["opponent"], job["repeat"])
        assert job["action"] not in branches[key]
        branches[key][job["action"]] = (trajectory, points, result["reason"], len(log))
    cases = {}
    for case in plan["cases"].values():
        paired = [arms for (index, _, _), arms in branches.items() if index == case["index"]]
        assert len(paired) == len(plan["opponents"]) * plan["repeats"] and all(set(x) == {0, 1} for x in paired)
        native_points, proposed_points = [sum(pair[a][1] for pair in paired) for a in (0, 1)]
        cases[case["id"]] = dict(cohort=case["proposal"]["cohort"], actions=case["actions"], ply=case["ply"],
                                 nativePoints=native_points, exchangePoints=proposed_points, outOf=len(paired))
    transfer = [arms for (index, _, _), arms in branches.items() if plan["cases"][str(index)]["proposal"]["cohort"] == "transfer"]
    horizons = {}
    for h in HORIZONS:
        # Only compare positions while both games are still live. Count exclusions
        # because the material comparison is conditional on surviving to this ply.
        stay = [pair for pair in transfer if min(pair[a][3] for a in (0, 1)) > h]
        margins = [new[0][h-1] - old[0][h-1] for old, new in ((pair[0], pair[1]) for pair in stay)]
        horizons[str(h)] = dict(livePairs=len(stay), pairsExcluded=len(transfer)-len(stay),
                                meanPairedMaterialDifference=statistics.mean(margins) if margins else None,
                                better=sum(d>0 for d in margins), worse=sum(d<0 for d in margins),
                                equal=sum(d==0 for d in margins))
    transfer_cases = [c for c in cases.values() if c["cohort"]=="transfer"]
    spread = Counter("ahead" if c["exchangePoints"] > c["nativePoints"] else
                     "behind" if c["exchangePoints"] < c["nativePoints"] else "tied" for c in transfer_cases)
    return dict(independentReview=sha(root/"independent-review.json"), cases=cases,
                transferFamilies=spread, transferMaterial=horizons)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("protocol", type=Path)
    args = parser.parse_args()
    with compute_slot("inspect paired material and final tournament points"):
        protocol = read(args.protocol)
        result = describe(protocol)
        path = ROOT / protocol["output"] / "material-outcomes.json"
        if path.exists():
            assert read(path) == result
        else:
            save(path, result)
        print(json.dumps({k:v for k,v in result.items() if k != "cases"}))

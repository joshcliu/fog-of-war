"""Describe scored planner moves and check if a single continuation transfers across defenders."""
from collections import Counter
from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha


def summarize(folder):
    protocol = read(folder / "protocol.json")
    review = read(folder / "independent-review.json")
    assert review == read(folder / "review.json")
    cases = list(protocol["cases"].values())
    opponents = protocol["opponents"]
    assert len(opponents) == 2 and protocol["repeats"] == 2
    returns = {}
    for job in protocol["jobs"]:
        case = protocol["cases"][str(job["parent"])]
        row = read(folder / f"branch-{job['index']:04d}" / "result.json")
        assert row["job"] == job and row["status"] == "complete"
        key = (case["id"], job["opponent"], job["repeat"], case["actions"][job["action"]])
        assert key not in returns
        returns[key] = .5 if row["result"] == "1/2-1/2" else float((row["result"] == "1-0") == (case["side"] == "white"))
    assert len(returns) == review["distinctTerminalGames"]
    counts = {}
    transfers = {}
    examples = {}
    for index, defender in enumerate(opponents):
        other = opponents[1-index]
        totals = {arm: Counter() for arm in ("native", "diverse", "one")}
        selected = 0
        switches = 0
        alternatives = 0
        by_position = {}
        for case in cases:
            policy = case["policy"]
            ordered = list(dict.fromkeys(policy[arm] for arm in ("native", "diverse", "one")))
            by_arm = Counter()
            for repeat in range(2):
                for arm, action in policy.items():
                    points = returns[case["id"], defender, repeat, action]
                    totals[arm][{1.: "wins", .5: "draws", 0.: "losses"}[points]] += 1
                    by_arm[arm] += points
                # A single rollout against the other defender picks a move. Evaluate it
                # on the opposite repeat against this defender. Prefer native on ties.
                chosen = max(ordered, key=lambda a: returns[case["id"], other, 1-repeat, a])
                if chosen != policy["native"]:
                    switches += 1
                    alternatives += returns[case["id"], defender, repeat, chosen] - returns[case["id"], defender, repeat, policy["native"]]
                selected += returns[case["id"], defender, repeat, chosen]
            by_position[case["id"]] = dict(by_arm)
        for arm, wdl in totals.items():
            assert sum(wdl.values()) == len(cases)*2
            assert wdl["wins"] + .5*wdl["draws"] == review["scores"][defender]["points"][arm]
        counts[defender] = totals
        transfers[defender] = dict(selectionOpponent=other, points=selected, movesDifferentFromNative=switches,
                                   netPointsVsNativeOnSwitches=alternatives, evaluated=len(cases)*2)
        examples[defender] = by_position
    return dict(sourceReview=sha(folder/"independent-review.json"), source=sha(Path(__file__)), pointsByPosition=examples,
                winDrawLoss=counts, oppositeDefenderAndRepeat=transfers,
                interpretation="Post-hoc descriptive comparison. The selector observes one offline outcome for each distinct move from the actual hidden state with the other defender and opposite repeat. Ties favor native, then four boards, then one. This is unavailable during live play.")


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    with compute_slot("describe completed cross-play planner returns"):
        result = summarize(folder)
        target = folder / "outcome-breakdown.json"
        if target.exists():
            assert read(target) == result
        else:
            save(target, result)
        print(json.dumps({k: result[k] for k in ("winDrawLoss", "oppositeDefenderAndRepeat")}))

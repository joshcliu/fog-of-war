"""Independently reconstruct the missing-control result from private transcripts and replays."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.continual_search.startup_admission import audit as startup
from benchmarks.live_belief.study import activation, audited_result
from benchmarks.search_value_checkpoint.study import metrics
from benchmarks.submission_composition.study import read, save, sha
from benchmarks.tactical_frontier.matched_parent import compare


def review(plan_path):
    plan = read(plan_path)
    output = ROOT / plan["output"]
    assert plan == read(output / "protocol.json")
    original = read(output / "review.json")
    qualification = read(output / "qualification.json")
    assert qualification["archive"] == original["archive"] == plan["remoteHashes"][plan["frozenParent"]]
    pins = read(output / "pins.json")
    for name, digest in {**plan["hashes"], **plan["remoteHashes"]}.items():
        assert pins[name] == digest
    for name, digest in pins.items():
        if (ROOT / name).is_file():
            assert sha(ROOT / name) == digest, name
    roster = read(output / "roster.json")["bots"]
    records = []
    events = 0
    for spec in plan["games"]:
        game = output / spec["arm"] / spec["id"] / "game"
        result = read(game / "summary.json")
        replay = read(game / "replay.json")
        assert spec == read(game / "spec.json") and all(result[k] == v for k, v in spec.items())
        assert result["failure"] is None
        assert replay[spec["color"]] == read(game / "candidate.launch.json")["candidate"] == plan["labels"]["live"]
        groups = [metrics(game / (seat + ".jsonl")) for seat in ("candidate", "opponent")]
        audit = audited_result(replay, groups, result, [roster["candidate"], roster[spec["opponent"]]], plan["clocks"]["population"])
        official_audit = read(game / "audit.json")
        assert official_audit["passed"] and official_audit["retainedDeadlineEvents"] == audit["retainedDeadlineEvents"]
        events += len(audit["retainedDeadlineEvents"])
        assert activation(groups[0], "live") == read(game / "activation.json")
        if spec["opponent"] == "frozen":
            activation(groups[1], "release")
            assert read(game / "opponent.launch.json")["candidate"] == plan["labels"]["release"]
        records.append(result)
    comparisons = compare(plan, records)
    assert all(original[key] == value for key, value in comparisons.items())
    starts = startup(sorted(output.glob("*/*/game/startup-admission.jsonl")), plan["resources"]["startupSlots"])
    assert len(records) == original["games"] == 72 and original["failures"] == 0
    assert starts["initializations"] == len(records) * 2
    result = dict(**comparisons, games=len(records), verifiedStarts=starts["initializations"], forfeits=0,
                  retainedDeadlines=events, archive=original["archive"])
    target = output / "independent-review.json"
    if target.exists():
        assert read(target) == result
    else:
        save(target, result)
    print(result)


if __name__ == "__main__":
    with compute_slot("replay all matched parent controls"):
        review(Path(sys.argv[1]))

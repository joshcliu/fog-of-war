"""Audit every sealed result after the strict stop, preserving the original outcome."""
from collections import Counter, defaultdict
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.continual_search.startup_admission import audit as admission
from benchmarks.leaf_learning.closed_review import final_decision
from benchmarks.live_belief.study import audited_result
from benchmarks.misty_goal_roster.match import closed_audit
from benchmarks.search_value_checkpoint.study import metrics
from benchmarks.submission_composition.study import read, save, sha
from benchmarks.visible_defense.native import ARCHIVE


def review(path):
    p = read(path)
    out = ROOT / p["output"]
    assert read(out / "protocol.json") == p and (out / "failure.json").is_file()
    package = sha(out / ARCHIVE)
    assert package == read(out / "qualification.json")["archive"]
    pins = read(out / "pins.json")
    for n, h in {**p["hashes"], **p["remoteHashes"]}.items():
        assert pins[n] == h
    for n, h in pins.items():
        if (ROOT / n).is_file():
            assert sha(ROOT / n) == h, n
    roster = read(out / "roster.json")["bots"]
    cells, examples, failures, missing = defaultdict(Counter), [], [], []
    paired = defaultdict(dict)
    for s in p["games"]:
        root = out / s["arm"] / s["id"] / "game"
        if not (root / "summary.json").is_file():
            assert not (root / "replay.json").exists()
            missing.append(s["id"])
            continue
        rp, g = read(root / "replay.json"), read(root / "summary.json")
        assert read(root / "spec.json") == s and all(g[k] == v for k,v in s.items())
        assert rp[s["color"]] == read(root / "candidate.launch.json")["candidate"] == p["labels"][s["arm"]]
        groups = [metrics(root / (n + ".jsonl")) for n in ("candidate", "opponent")]
        specs = [roster["candidate"], roster[s["opponent"]]]
        clock = p["clocks"][s["stage"]]
        if (root / "audit.json").is_file():
            assert read(root / "audit.json")["passed"] and (root / "activation.json").is_file()
            closed_audit(rp, groups, g, specs, clock)
        else:
            assert (root / "audit-failure.json").exists()
            try:
                closed_audit(rp, groups, g, specs, clock)
            except AssertionError:
                raw = audited_result(rp, groups, g, specs, clock)["retainedDeadlineEvents"]
                assert raw
                failures.append(dict(id=s["id"], originalAudit=read(root / "audit-failure.json"), events=raw))
            else:
                raise AssertionError("original failure was not reproduced")
        cell = cells["/".join(s[k] for k in ("stage", "arm", "opponent"))]
        cell.update(games=1, points=g["score"], candidateErrors=sum(bool(r.get("error")) for r in groups[0]),
                    opponentErrors=sum(bool(r.get("error")) for r in groups[1]), forfeits=int(g["failure"] is not None),
                    candidateEmergency=sum(r.get("source") == "emergency" for r in groups[0]),
                    candidateEmpty=sum(r.get("currentWorlds") == 0 for r in groups[0]))
        cell[{0: "losses", .5: "draws", 1: "wins"}[g["score"]]] += 1
        if s["stage"] == "population":
            paired[s["arm"],s["opponent"]][s["seed"],s["color"]] = g["score"]
            if s["arm"] == "visible" and s["opponent"] == "frozen" and g["reason"] == "King capturable":
                actor = dict(s)
                if g["score"] == 1:
                    actor["color"] = "black" if s["color"] == "white" else "white"
                examples.append(dict(candidateScore=g["score"], **final_decision(actor, rp["frames"], groups[int(g["score"])][-1])))
    comparisons = {}
    for op in ("frozen", "auxiliary", "misty-opening"):
        a, b = paired["visible",op], paired["slip" if op=="frozen" else "release",op]
        seeds = sorted({s for s,c in a.keys() & b.keys() if all((s,k) in a and (s,k) in b for k in ("white","black"))})
        comparisons[op] = dict(completeFamilies=len(seeds), candidate=sum(a[s,c] for s in seeds for c in ("white","black")),
                               control=sum(b[s,c] for s in seeds for c in ("white","black")))
    startup = admission(sorted(out.glob("*/*/game/startup-admission.jsonl")), p["resources"]["startupSlots"])
    total = sum(x["games"] for x in cells.values())
    assert 2*total == startup["initializations"] and total + len(missing) == len(p["games"])
    record = dict(qualifiedForConfirmation=False, completed=total, unplayed=len(missing), cells=cells,
                  completedMatchedComparisons=comparisons, failedAudits=failures, unplayedIds=missing,
                  archive=package, plan=sha(path), processStarts=startup["initializations"], examples=examples)
    target = out / "interrupted-review.json"
    if target.exists(): assert read(target) == record
    else: save(target, record)
    dest = ROOT / "dist" / ARCHIVE
    if dest.exists(): assert sha(dest) == package
    else: os.link(out / ARCHIVE, dest)
    print(total, len(missing), len(failures), comparisons)


if __name__ == "__main__":
    with compute_slot("independent replay review after original stop"):
        review(Path(sys.argv[1]))

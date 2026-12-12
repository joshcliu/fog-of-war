"""Recount the four paired cells and check what each component did in normal games."""
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]

from benchmarks.continual_search.startup_admission import audit as startup_audit
from benchmarks.history_frontier.build import ADAPTER, RUST, SOLVER
from benchmarks.history_frontier.study import activation, summarize
from benchmarks.leaf_learning.closed_review import final_decision
from benchmarks.live_belief.study import audited_result
from benchmarks.misty_soft_selection.startup_contract import audit_startup
from benchmarks.search_value_checkpoint.study import metrics
from benchmarks.submission_composition.study import read, save, sha


def common_positions(records):
    summary = {}
    for left, right in (("release","weight"), ("release","deep"), ("release","both"),
                        ("deep","both"), ("weight","both")):
        counts = Counter()
        for ident, (moves, turns) in records[left].items():
            other_moves, other_turns = records[right][ident]
            for ply, (m, n) in enumerate(zip(moves, other_moves)):
                # Compare decisions only while both sides played the same preceding moves.
                if ply in turns:
                    a, b = turns[ply], other_turns[ply]
                    counts["sharedDecisions"] += 1
                    counts["sharedWithWeightsOnRight"] += b["weighted"]
                    counts["nonemptyRightOnly"] += not a["worlds"] and bool(b["worlds"])
                    counts["nonemptyLeftOnly"] += bool(a["worlds"]) and not b["worlds"]
                    if m != n:
                        counts["firstDifferenceByCandidate"] += 1
                        counts["firstDifferenceWithWeightsOnRight"] += b["weighted"]
                if m != n:
                    if ply not in turns:
                        counts["firstDifferenceByFrozenOpponent"] += 1
                    break
            else:
                counts["identicalOrPrefix"] += 1
        summary[left+"/"+right] = dict(counts)
    return summary


def package_differences(output):
    arms = ("release","weight","deep","both")
    files = {arm:read(output/arm/"package/package-manifest.json")["files"] for arm in arms}
    base = files["release"]
    native, = [k for k in base if k.startswith("correctness/native/") and k.endswith(".so")]
    shared = {"launch.py",ADAPTER}
    weighted = {SOLVER,"history_weights.py","history-frontier.so","history-odds.json","history-head.json"}
    deep = {RUST,native}
    differences = {}
    for arm, expected in (("weight",weighted),("deep",deep),("both",weighted|deep)):
        assert base.keys() <= files[arm].keys()
        changed = {k for k,v in files[arm].items() if v != base.get(k)}
        assert changed == shared|expected,(arm,changed)
        differences[arm] = sorted(changed)
    assert all(files["both"][k] == files["weight"][k] for k in weighted)
    assert all(files["both"][k] == files["deep"][k] for k in deep)
    return differences


def review(plan_path):
    plan = read(plan_path)
    output = ROOT / plan["output"]
    remote = read(output / "review.json")
    pins = read(output / "pins.json")
    registered = {**plan["hashes"], **plan["remoteHashes"]}
    assert all(pins[name] == h for name, h in registered.items())
    local_pins = {n: h for n, h in pins.items() if (ROOT / n).is_file()}
    for name, expected in local_pins.items():
        assert sha(ROOT / name) == expected, name
    package_shas = read(output / "qualification.json")["archives"]
    assert all(sha(output / (name + ".zip")) == h for name, h in package_shas.items())
    roster = read(output / "roster.json")["bots"]
    results = []
    arms = defaultdict(Counter)
    phases = defaultdict(Counter)
    examples = defaultdict(list)
    iterations = defaultdict(list)
    records = defaultdict(dict)
    for spec in plan["games"]:
        stage, arm, color = (spec[k] for k in ("stage","arm","color"))
        base = output / arm / spec["id"] / "game"
        assert read(base / "spec.json") == spec
        result = read(base / "summary.json")
        assert all(result[k] == v for k,v in spec.items()) and not result["failure"]
        replay = read(base / "replay.json")
        roles = ("candidate", "opponent")
        streams = [metrics(base / (role+".jsonl")) for role in roles]
        for label, role, rows, seat in zip((arm,"release"),roles,streams,(color, "black" if color=="white" else "white")):
            assert read(base / (role+".launch.json"))["candidate"] == replay[seat] == plan["labels"][label]
            stats = activation(rows,label)
            if role == "candidate":
                assert stats == read(base / "activation.json")
        independent = audited_result(replay,streams,result,[roster["candidate"],roster["frozen"]],plan["clocks"][stage])
        independent["startup"] = audit_startup(replay)
        original = read(base / "audit.json")
        assert original["passed"] and all(original[k] == v for k,v in independent.items())
        results.append(result)
        if stage != "population":
            continue
        counts = arms[arm]
        counts[{0:"losses",.5:"draws",1:"wins"}[result["score"]]] += 1
        counts[color+"Points"] += result["score"]
        ever_empty = any(row["currentWorlds"] == 0 for row in streams[0])
        counts["gamesWithEmptyBelief"] += ever_empty
        if result["score"] == 0:
            counts["lossesWithAnyEmptyBelief"] += ever_empty
            counts["lossesEndingOnEmergency"] += streams[0][-1]["source"] == "emergency"
        records[arm][spec["seed"],color] = (
            [f["move"] for f in replay["frames"][1:]],
            {r["ply"]:dict(worlds=r["currentWorlds"], weighted=r.get("historyWeight", {}).get("passes",0)>0)
             for r in streams[0]})
        for r in streams[0]:
            phase = "first20Plies" if r["ply"]<20 else "later"
            phase_counts = phases[arm+"/"+phase]
            phase_counts["decisions"] += 1
            phase_counts["empty"] += r["currentWorlds"] == 0
            phase_counts["emergency"] += r["source"] == "emergency"
            w = r.get("historyWeight")
            if w:
                phase_counts["filterCurrent"] += w["particles"]>0 and w["depth"]==w["events"]
                phase_counts["weighted"] += w["passes"]>0
            if r["iterations"]:
                iterations[arm].append(r["iterations"])
        if result["score"] in (0,1) and result["reason"] == "King capturable":
            # Inspect the losing player's private support before their final move.
            loser = 0 if result["score"] == 0 else 1
            last = streams[loser][-1]
            seat = color if loser==0 else ("black" if color=="white" else "white")
            detail = final_decision(dict(spec,color=seat),replay["frames"],last)
            detail.update(candidateScore=result["score"], candidateColor=color,
                          losingBotWasCandidate=loser==0, weightingAtMove=last.get("historyWeight"))
            examples[arm].append(detail)
    assert len(results) == remote["games"] == len(plan["games"])
    startups = startup_audit(sorted(output.glob("*/*/game/startup-admission.jsonl")),plan["resources"]["startupSlots"])
    assert startups["initializations"] == 2*len(results)
    recount = summarize(plan,results)
    assert all(v == remote[k] for k,v in recount.items())
    receipt = dict(registeredPins=len(registered), localPinsVerified=len(local_pins),
                   packageDifferences=package_differences(output),
                   startups=startups["initializations"],auditedGames=len(results),**recount,
                   outcomes=dict(arms), phases=dict(phases), kingLosses=dict(examples),
                   identicalPositionComparisons=common_positions(records),
                   medianIterationsOnSearchedTurns={a:median(v) for a,v in iterations.items()})
    target=output/"independent-review.json"
    if target.exists():
        assert read(target)==receipt
    else:
        save(target,receipt)
    print({k:receipt[k] for k in ("auditedGames","outcomes","eligible","medianIterationsOnSearchedTurns")})


if __name__=="__main__":
    review(Path(sys.argv[1]))

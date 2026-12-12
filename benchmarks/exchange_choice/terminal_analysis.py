"""Describe the outcomes of sealed move choices and how long their material gains lasted."""
from collections import Counter, defaultdict
import json
from pathlib import Path
from statistics import mean
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
from referee import FowBoard, observation
from benchmarks.compute_slot import compute_slot
from benchmarks.leaf_learning.closed_review import material
from benchmarks.submission_composition.study import read, save, sha


def describe():
    design = read(ROOT/"benchmarks/exchange_choice/learned_choice_design.json")
    p = read(ROOT/design["branchProtocol"])
    archive = ROOT/p["output"]
    out = ROOT/"results"/design["id"]
    if (archive/"failure.json").exists():
        receipt = ROOT/"results/local-exchange-choice-failure-review-2026-11-18-v1/review.json"
        terminal = read(receipt)
        assert terminal["games"] == 256 and terminal["failedReceipt"] == sha(archive/"failure.json")
        assert terminal["eligibleForGames"] is False
    else:
        receipt = out/"terminal-review.json"
        terminal = read(receipt)
        assert terminal["auditedBranchReviewHash"] == sha(archive/"review.json")
    assert read(out/"terminal-rules-audit.json")["largestScoreChange"] == 0
    pins = read(archive/"pins.json")
    assert pins == {**p["hashes"], **p["remoteHashes"]}
    local_pins = [k for k in pins if (ROOT/k).is_file()]
    assert all(sha(ROOT/k) == pins[k] for k in local_pins)
    learned = {r["index"]: r for r in read(out/"choices.json")["cases"]}
    traces = defaultdict(dict)
    for j in p["jobs"]:
        c = p["cases"][str(j["parent"])]
        side = c["side"] == "white"
        board = FowBoard()
        prefix = read(ROOT/p["discovery"]/c["id"]/"prefix.json")
        for ply in prefix:
            board.push_uci(ply["move"])
        assert board.turn == side and observation(board, side) == c["proposal"]["observation"]
        folder = archive/f"branch-{j['index']:04d}"
        result = read(folder/"result.json")
        moves = [json.loads(line) for line in (folder/"moves.jsonl").read_text().splitlines()]
        assert result["plies"] == len(moves) and moves[0]["move"] == c["actions"][j["action"]]
        balances = []
        for move in moves[:12]:
            board.push_uci(move["move"])
            balances.append(material(board, side))
        traces[j["parent"],j["opponent"],j["repeat"]][j["action"]] = dict(
            material=balances, result=result["result"], plies=len(moves), reason=result["reason"],
            firstMoves=[m["move"] for m in moves[:6]], branch=j["index"],
            points={"1-0":float(side),"0-1":float(not side),"1/2-1/2":.5}[result["result"]])
    horizons = {}
    for h in (2,6,12):
        margins = [pair[1]["material"][h-1]-pair[0]["material"][h-1] for pair in traces.values()
                   if min(v["plies"] for v in pair.values()) > h]
        horizons[h] = dict(livePairs=len(margins),excluded=len(traces)-len(margins),
                           gain=mean(margins),better=sum(x>0 for x in margins),
                           worse=sum(x<0 for x in margins),equal=margins.count(0))
    families = []
    groups = defaultdict(list)
    for record in terminal["cases"]:
        i = record["index"]
        row = learned[i]
        diffs = [pair[1]["points"] - pair[0]["points"] for (idx,_,_),pair in traces.items() if i==idx]
        assert len(diffs)==4
        gain = mean(diffs)
        assert gain == sum(b-a for a,b in record["points"].values())/4
        estimate = row["values"][1] - row["values"][0]
        groups["switch" if row["selected"] else "keep"].append(gain)
        families.append(dict(index=i, seed=row["origin"], ply=row["ply"], actions=row["actions"], points=record["points"],
                             estimate=estimate, gain=gain, predictionError=estimate-gain, switched=row["selected"]))
    examples = []
    for f in (min(families,key=lambda x:x["predictionError"]),max(families,key=lambda x:x["predictionError"])):
        examples.append(dict(family=f,pairedFirstRepeat={op:traces[f["index"],op,0] for op in p["opponents"]}))
    summaries = {}
    for group, gains in groups.items():
        summaries[group] = dict(n=len(gains), alternativeGain=mean(gains), better=sum(v>0 for v in gains),
                                tied=gains.count(0.), worse=sum(v<0 for v in gains))
    outcomes = Counter(t["reason"] for pair in traces.values() for t in pair.values())
    report = dict(terminalHash=sha(receipt), localPins=len(local_pins), registeredPins=len(pins),
                  horizons=horizons, terminalReasons=dict(outcomes), groups=summaries, examples=examples, families=families)
    # JSON object keys are strings after serialization.
    report = json.loads(json.dumps(report))
    dest = out/"game-analysis.json"
    if dest.exists():
        assert read(dest) == report
    else:
        save(dest, report)
    print(json.dumps({k:v for k,v in report.items() if k not in ("examples","families")}))


if __name__ == "__main__":
    with compute_slot("matched exchange game and material analysis"):
        describe()

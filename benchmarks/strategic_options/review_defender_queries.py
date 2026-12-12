"""Independently check the Linux decisions, private-view equivalences, and origin-weighted scores."""
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.continuation_value.actor_v3 import digest
from benchmarks.opponent_portfolio.review import viewrpc
from benchmarks.submission_composition.study import read, save, sha


def review(plan):
    root = ROOT/plan["output"]
    assert plan == read(root/"protocol.json") and not (root/"failure.json").exists()
    pins = read(root/"pins.json")
    for name, value in {**plan["hashes"], **plan["remoteHashes"]}.items():
        assert pins[name] == value
        assert sha(ROOT/name) == value, name
    assert read(ROOT/"results/remote-jobs"/plan["id"]/"state.json")["status"] == "completed"
    assert (root/"parity/parity.json").is_file()
    hw = read(root/"hardware.json")
    lanes = {tuple(lane) for lane in hw["lanes"]}
    assert len(lanes) == hw["workers"] and len(set(cpu for lane in lanes for cpu in lane))==4*len(lanes)
    cases = read(ROOT/plan["queries"])
    report = read(root/"review.json")
    records = defaultdict(dict)
    raw_sources, errors = Counter(), Counter()
    max_over = peak = captures = exposure = 0
    latencies = []
    for job in plan["jobs"]:
        i, ci = job["index"], job["case"]
        Q = cases[ci]
        d = root/f"query-{i:04d}"
        assert read(root/f"done-{i:04d}.json") == {"index":i, "ok":True}
        res = read(d/"execution"/"execution.json")
        assert not res.get("error") and res["returncode"]==read(d/"actor"/"exit.json")["returncode"]==0
        assert tuple(read(d/"execution"/"command.json")["cpuLane"]) in lanes
        peak = max(peak,res["peakProcessTreeRssBytes"])
        assert peak <= 8*1024**3
        init,restore,query,close = list(viewrpc(d/"actor"))
        assert init[0] == {"side":Q["side"]} and init[1]["ready"]
        assert set(Q["private"])=={"observations","ownMoves"}
        assert restore[0]==dict(op="restore",seconds=120.,**Q["private"])
        assert restore[1]["transcriptSha256"]==digest(Q["private"]) and restore[1]["complete"]
        assert query[0] == dict(op="play",clock=Q["clock"],increment=2.,iterations=None)
        reply = query[1]
        assert reply["observation"]==restore[1]["observation"]==Q["private"]["observations"][-1]
        assert Q["ply"]==restore[1]["endpoint"]==reply["ply"] and Q["legal"]==reply["legal"]==restore[1]["legal"]
        m, r = reply["move"], reply["row"]
        assert m in Q["legal"] and m==r["move"] and close==({"op":"close"},{"closed":True})
        assert 0 <= reply["seconds"] < Q["clock"]
        max_over=max(max_over,reply["seconds"]-r["budgetSeconds"])
        assert max_over<=.35
        raw_sources[r["source"]]+=1
        if r.get("error"):
            errors[r["error"]] += 1
        latencies.append(reply["seconds"])
        records[ci][job["bot"],job["repeat"]] = m
        if Q["witness"]:
            exposure += 1
            captures += int(m in Q["witness"])
    assert len(records)==len(cases)
    by_history, scores = defaultdict(list),defaultdict(list)
    for i,c in enumerate(cases):
        by_history[digest(c["private"])].append(i)
        moves = records[i]
        top = max(sorted(c["behavior"]),key=c["behavior"].get)
        scored = report["cases"][i]
        assert scored["votes"] == Counter(moves.values()) and scored["choices"]==c["moves"] and scored["topBehavior"]==top
        for (bot,rep),m in moves.items():
            opposite="release" if bot=="misty-resolve" else "misty-resolve"
            scores[i].append(int(moves[opposite,1-rep]==m)-int(top==m))
    twins = []
    for ids in by_history.values():
        if len(ids)==1:
            continue
        a = cases[ids[0]]
        assert all(all(cases[i][key]==a[key] for key in ("origin","clock","behavior","witness","legal")) for i in ids)
        twins.append(dict(cases=ids,moves=[cases[i]["moves"] for i in ids],origin=a["origin"]))
    groups=defaultdict(list)
    firsts=defaultdict(list)
    for i,c in enumerate(cases):
        groups[c["origin"]].extend(scores[i])
        if i == by_history[digest(c["private"])][0]:
            firsts[c["origin"]].extend(scores[i])
    delta=mean(mean(x) for x in groups.values())
    assert abs(delta-report["meanOpeningGain"])<1e-12 and raw_sources==report["sources"]
    result=dict(queries=len(plan["jobs"]),counterfactualPositions=len(cases),privateTranscripts=len(by_history),
                origins=len(groups),identicalPrivateInputs=twins,workers=hw["workers"],peakWorkerBytes=peak,
                maxSecondsAboveNominal=max_over,actualSources=raw_sources,reportedErrors=errors,
                minMoveSeconds=min(latencies),maxMoveSeconds=max(latencies),tacticalDecisions=exposure,
                tacticalTaken=captures,originBalancedGain=delta,
                deduplicatedGain=mean(mean(x) for x in firsts.values()),registeredGate=report["passed"])
    save(root/"independent-review.json",result)
    print(json.dumps(result))


if __name__=="__main__":
    with compute_slot("verify private defender decisions from closed wire records"):
        review(read(Path(sys.argv[1])))

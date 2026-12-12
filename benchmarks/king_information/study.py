"""Freeze private move choices before joining archived paired terminal outcomes."""
from collections import Counter, defaultdict
import json
from pathlib import Path
import statistics
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.correction_returns.shortlist_value import family, fit, predict, interval, OPPONENTS
from benchmarks.king_information.policy import compare, native_pair, should_switch
from benchmarks.public_policy.private_stream import Stream
from benchmarks.submission_composition.study import read, save, sha
from benchmarks.reply_frequency.study import digest

PLAN = ROOT/"benchmarks/plans/local-king-information-2026-11-14-v1.json"


def evaluate_game(folder, side, target=None):
    rows = {r["ply"]:r for r in map(json.loads,(folder/"candidate.jsonl").read_text().splitlines())}
    frames = read(folder/"replay.json")["frames"]
    stream = Stream(side)
    visited = Counter()
    for frame in frames[:-1]:
        ply = frame["ply"]
        feature = stream.observe(frame[side],frame["clocks"][int(side=="black")])
        if feature is None:
            continue
        row = rows[ply]
        pair = (target["actions"] if target is not None and ply == target["ply"]
                else native_pair(row) if target is None else None)
        if pair:
            visited["offers"] += 1
            started = time.perf_counter()
            measurement = compare(row["roots"], feature["view"], set(feature["legal"]), pair)
            elapsed = time.perf_counter() - started
            visited["measured"] += measurement is not None
            if target is not None or should_switch(measurement):
                transcript = digest([side,*(f[side] for f in frames[:ply+1]),
                                     *(rows[j]["move"] for j in sorted(rows) if j<ply)])
                return dict(ply=ply,actions=pair,information=measurement,elapsed=elapsed,
                            history=transcript,source=folder.parent.name),visited
        stream.record(row["move"])
    return None,visited


def score_pairs(plan, rows):
    observations = {}
    for row in rows:
        spec = row["job"]
        assert spec == plan["jobs"][spec["index"]] and row["status"] == "complete"
        side = plan["cases"][str(spec["parent"])]["side"]
        result = row["result"]
        assert result in ("1-0","0-1","1/2-1/2")
        key = (spec["parent"],spec["opponent"],spec["repeat"])
        arms = observations.setdefault(key,{})
        assert spec["action"] not in arms
        arms[spec["action"]]=(row["receipt"],spec["seed"],.5 if result=="1/2-1/2" else float((result=="1-0")==(side=="white")))
    points = {}
    for case in plan["cases"].values():
        i = case["index"]
        for opp in OPPONENTS:
            pairs = [observations[i,opp,r] for r in range(4)]
            assert all(set(a)=={0,1} and a[0][:2]==a[1][:2] for a in pairs)
            points[i,opp]=[statistics.mean(a[j][2] for a in pairs) for j in (0,1)]
    assert len(observations)*2 == len(rows) == len(plan["jobs"])
    return points


def summarize(cases, choices, points):
    by_opponent = {}
    for opp in OPPONENTS:
        grouped = defaultdict(list)
        for c,keep in zip(cases,choices,strict=True):
            scores=points[c["index"],opp]
            grouped[family(c)].append(scores[int(keep)]-scores[0])
        means={k:statistics.mean(v) for k,v in grouped.items()}
        by_opponent[opp]=dict(meanGain=statistics.mean(means.values()),paired95=interval(means))
    return dict(switches=sum(choices),cases=len(cases),opponents=by_opponent)


def run():
    p=read(PLAN)
    out=ROOT/p["output"]
    out.mkdir(exist_ok=False)
    for path,expected in p["hashes"].items():
        assert sha(ROOT/path)==expected,path
    save(out/"protocol.json",p)
    branch=read(ROOT/p["branch"]/"protocol.json")
    choices={}
    sources={}
    for c in branch["cases"].values():
        folder=ROOT/p["oldOrigins"]/c["originGame"]/"game"
        for name in ("candidate.jsonl","replay.json"):
            key=str((folder/name).relative_to(ROOT))
            assert sha(ROOT/key)==branch["remoteHashes"][key]
        found,_=evaluate_game(folder,c["side"],c)
        assert found and list(found["actions"])==c["actions"]
        choices[str(c["index"])]=found
    save(out/"archived-choices.json",choices)
    supply=[]
    flow=Counter()
    roster=read(ROOT/p["supplyPlan"])
    for s in roster["games"]:
        if s["stage"]!="population":
            continue
        folder=ROOT/roster["output"]/s["id"]/"game"
        for name in ("candidate.jsonl","replay.json"):
            file=folder/name
            sources[str(file.relative_to(ROOT))]=sha(file)
        assert read(folder/"audit.json")["passed"]
        found,counts=evaluate_game(folder,s["color"])
        flow.update(counts)
        if found:
            supply.append(dict(**found,side=s["color"],opponent=s["opponent"],seed=s["seed"]))
    save(out/"native-choices.json",supply)
    save(out/"supply-source-pins.json",sources)
    # Auxiliary source-game outcomes never determine eligibility. Group both colors of the same seed.
    families={(c["opponent"],c["seed"]) for c in supply}
    history_counts=Counter(c["side"] for c in {r["history"]:r for r in supply}.values())
    opportunity=(len(families)>=8 and len({r["history"] for r in supply})>=8
                 and all(history_counts[x]>=3 for x in ("black","white")))
    supply_result=dict(games=sum(s["stage"]=="population" for s in roster["games"]),families=len(families),
                       colors=history_counts,steps=flow,passed=opportunity)
    points=score_pairs(branch,read(ROOT/p["branch"]/"rows.json"))
    partitions=defaultdict(list)
    for case in branch["cases"].values():
        ev=choices[str(case["index"])]["information"]
        partitions[case["split"]].append(dict(case,privateFeatures=[*case["privateFeatures"],ev["gainBits"] if ev else 0.]))
    model=fit(partitions["train"],points)
    save(out/"ridge.json",model)
    result=dict(supply=supply_result,archivedMeasured=sum(v["information"] is not None for v in choices.values()),
                countArchived=len(choices),oldBranches=len(branch["jobs"]),threshold=.025,heldoutOpened=False)
    for phase in ("train","validation","test"):
        cases=partitions[phase]
        learned=[choices[str(c["index"])]["information"] is not None and predict(model,c)>.025 for c in cases]
        fixed=[should_switch(choices[str(c["index"])]["information"]) for c in cases]
        result[phase]=dict(learned=summarize(cases,learned,points),fixed=summarize(cases,fixed,points))
        if phase=="validation":
            if (sum(learned)<2 or any(m["meanGain"]<=0 for m in result[phase]["learned"]["opponents"].values())):
                break
            result["heldoutOpened"]=True
    save(out/"result.json",result)
    print(json.dumps(result))

if __name__=="__main__":
    with compute_slot("evaluate the value of king information on private decisions and paired terminal returns"):
        run()

"""Audit every clocked continuation and report how many immediate escapes converted."""
from collections import Counter, defaultdict
import argparse
import json
from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
from referee import outcome, position_key
from benchmarks.compute_slot import compute_slot
from benchmarks.continuation_value.actor_v3 import digest
from benchmarks.correction_returns.branch import position
from benchmarks.scouting_value.register_emergency_returns import ID
from benchmarks.second_opinion.review_branches import review
from benchmarks.submission_composition.study import read, save, sha


def recovery_overlap(plan, cases):
    older = ROOT / "results/sketch5-recovery-agreement-2026-11-14-v1"
    controls = {r["sourceReplay"]:r for r in read(older/"protocol.json")["cases"]}
    audits = {r["case"]:r for r in read(older/"agreement-review.json")["cases"]}
    groups = {}
    for k,c in plan["cases"].items():
        source = controls.get(c["folder"]+"/replay.json")
        if source is None:
            continue
        audit = audits[source["id"]]
        if c["ply"] != audit["ply"]:
            continue
        old = read(ROOT/source["private"])
        new = read(ROOT/plan["discovery"]/c["id"]/(c["side"]+"-private.json"))
        assert old["side"] == new["side"] and old["observations"] == new["observations"]
        assert {str(int(i)-1):m for i,m in old["ownMoves"].items()} == new["ownMoves"]
        assert old["original"] == c["actions"][0] and abs(old["clock"]-new["clock"]) < 1.e-5
        label = "recoveryFoundBoards" if audit["witnessed"] else "recoveryFoundZero"
        group = groups.setdefault(label,dict(origins=0, recoverySeconds=[], score=defaultdict(lambda:[0.,0.])))
        group["origins"] += 1
        group["recoverySeconds"].append(audit["fullSeconds"])
        for opponent,points in cases[k]["score"].items():
            for i,pts in enumerate(points):
                group["score"][opponent][i] += pts
    return groups


def audit(path):
    plan = read(path)
    folder = ROOT / plan["output"]
    assert read(folder / "protocol.json") == plan
    archived = read(ROOT / "results/local-archived-emergency-choices-2026-11-15-v1/audit.json")
    source = {(r["path"],r["ply"]): r for r in archived if r["group"] == "linux"}
    pins = read(folder / "pins.json")
    for name,expected in {**plan["hashes"], **plan["remoteHashes"]}.items():
        assert pins[name] == expected
        if (ROOT/name).is_file():
            assert sha(ROOT/name) == expected, name
    assert read(folder/"parity/parity.json")["checkedFields"] == ["move","digest","ply","currentWorlds","source","roots"]
    review(folder)
    cases = {}
    for k,c in plan["cases"].items():
        board,reps,_,private = position(plan,c)
        a = source[c["folder"]+"/replay.json",c["ply"]]
        assert [a["moves"][0],a["moves"][2]] == c["actions"]
        survival=[]
        for m in c["actions"]:
            board.push_uci(m)
            key=position_key(board)
            reps[key]+=1
            end=outcome(board,reps)
            survival.append(end is None or end[0]!=("0-1" if c["side"]=="white" else "1-0"))
            reps[key]-=1
            board.pop()
        assert survival == [a["survive"][0],a["survive"][2]]
        cases[k] = dict(game=c["originGame"], ply=c["ply"], side=c["side"], actions=c["actions"], survival=survival,
                        history={s:digest({k:v[k] for k in ("observations","ownMoves")}) for s,v in private.items()},
                        score=defaultdict(lambda:[0.,0.]))
    rows=read(folder/"rows.json")
    assert len(rows) == len(plan["jobs"])
    actors = Counter()
    for row in rows:
        assert row["status"]=="complete"
        job=row["job"]
        case=cases[str(job["parent"])]
        branch=folder/f"branch-{job['index']:04d}"
        assert read(branch/"execution/execution.json")["returncode"] == 0
        for seat in ("white","black"):
            assert row["receipt"][seat]["history"]==case["history"][seat]
            assert read(branch/seat/"exit.json")["returncode"]==0
            start=list(map(json.loads,(branch/seat/"startup.jsonl").read_text().splitlines()))
            assert [r["event"] for r in start]==["queued","acquired","released"] and start[-1]["error"] is None
            actors["cleanExits"]+=1
        points=.5 if row["result"]=="1/2-1/2" else float((row["result"]=="1-0")==(case["side"]=="white"))
        case["score"][job["opponent"]][job["action"]]+=points
    by_type={}
    totals=read(folder/"comparison.json")
    for label, records in (("immediateRescue",[c for c in cases.values() if c["survival"]==[False,True]]),
                           ("other",[c for c in cases.values() if c["survival"]!=[False,True]])):
        by_type[label] = dict(origins=len(records),points={o:[sum(r["score"][o][i] for r in records) for i in (0,1)]
                                    for o in totals["opponents"]})
    for o in totals["opponents"]:
        p=totals["opponents"][o]
        assert [sum(c["score"][o][i] for c in cases.values()) for i in (0,1)]==[p["firstPoints"][0],p["alternativePoints"][0]]
    summary=dict(cleanActors=actors["cleanExits"], cases=cases, groups=by_type,
                 earlierClockStudyOverlap=recovery_overlap(plan,cases),
                 scoreThresholdPassed=totals["thresholdPassed"],
                 opponents={o:{k:v for k,v in p.items() if k!="gainByFamily"} for o,p in totals["opponents"].items()})
    save(folder/"emergency-return-audit.json",summary)
    print({k:v for k,v in summary.items() if k!="cases"})

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--plan",type=Path,default=ROOT / "benchmarks/plans" / (ID + ".json"))
    with compute_slot("audit emergency move points and cases under both frozen opponents"):
        audit(parser.parse_args().plan)

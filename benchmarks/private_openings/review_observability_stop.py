"""Re-audit the opening experiment's terminal games and its unplayed startup forfeit."""
from collections import Counter, defaultdict
from pathlib import Path
import json
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.continual_search.startup_admission import audit as startups
from benchmarks.plan_returns.opening_games import audit
from benchmarks.private_openings.observability_games import inspect_game
from benchmarks.submission_composition.study import read,save,sha

def review(plan_path):
    p=read(plan_path); root=ROOT/p["output"]
    assert p==read(root/"protocol.json") and (root/"failure.json").is_file()
    tables={k:read(ROOT/v) for k,v in p["tables"].items()}
    progress=[json.loads(l) for l in (root/"progress.jsonl").read_text().splitlines()]
    assert len(progress)==len({r["index"] for r in progress})
    points=defaultdict(lambda:defaultdict(Counter))
    errors=[]; failures=[]; switches=[]; observations=Counter(); sources=Counter()
    traces=[]
    for record in progress:
        g=p["games"][record["index"]]
        dest=root/g["id"]; folder=dest/"game"; spec=g["stage"]
        replay=read(folder/"replay.json"); score=read(folder/"score.json")
        assert score["game"]==g and replay["result"]==score["result"] and score["reason"]==replay["reason"]
        true_points=.5 if score["result"]=="1/2-1/2" else float((score["result"]=="1-0")==g["white"])
        assert score["points"]==true_points
        c=points[spec][g["arm"]+"/"+g["opponent"]]
        c["officialGames"]+=1; c["officialPoints"]+=true_points
        ex=read(dest/"execution.json")
        traces.append(folder/"admission.jsonl")
        if not record["ok"]:
            assert ex["returncode"]!=0
            side=score["failedSide"]; assert side==replay["failedSide"]
            sr,=replay["studentReports"]
            assert sr["ply"]==0 and len(replay["frames"])==1 and sr["phase"]=="initialization"
            last=replay["privateDiagnostics"][side].strip().splitlines()[-1]
            failures.append(dict(id=g["id"],side=side,stage=sr["phase"],atMs=sr["atMs"],officialPoints=true_points,
                                 finalError=last,trace=sha(folder/"replay.json")))
            continue
        assert ex["returncode"]==0 and not score["failedSide"]
        result=audit(g,replay,p["clocks"][spec],read(folder/"isolation.json"),
                     (folder/"actor.jsonl",folder/"opponent.jsonl"),tables.get(g["arm"],tables["reference"]))
        assert result==read(folder/"audit.json")
        extra=inspect_game(folder,g,tables)
        assert extra==read(folder/"opening-audit.json")
        errors.extend(dict(id=g["id"],**e) for e in extra["errors"])
        sources.update(extra["source"]);c["played"]+=1;c["playedPoints"]+=true_points;c["plies"]+=extra["plies"]
        if spec=="screen" and g["arm"]=="information":
            for note in extra["notes"]:
                if note["proposals"]["information"]!=note["proposals"]["reference"]:
                    applied=note["move"]==note["proposals"]["information"]
                    switches.append(dict(id=g["id"],side="white" if g["white"] else "black",applied=applied,
                                         points=true_points,**note))
                    observations["proposed"]+=1;observations["played"]+=int(applied)
    unstarted=[i for i in range(len(p["games"])) if i not in {r["index"] for r in progress}]
    assert all(not (root/p["games"][i]["id"]).exists() for i in unstarted)
    starts=startups(traces,1)
    assert sum(bool(r["error"]) for r in starts["intervals"])==len(failures)
    return dict(verifiedReceipts=len(progress),failed=failures,unstartedIndices=unstarted,points=points,
                applied=observations,switches=switches,internalDecisionErrors=errors,sources=sources,
                startups=starts["initializations"],peakStartup=starts["maximumConcurrentStartup"],protocol=sha(plan_path),
                eligibleForConfirmation=False)

if __name__=="__main__":
    with compute_slot("verify every completed opening game and account for the opponent startup failure"):
        p=ROOT/"benchmarks/plans/sketch5-observable-openings-2026-11-18-v1.json"
        report=review(p)
        save(ROOT/"results/local-observable-opening-stop-2026-11-18-v1.json",report)
        print(json.dumps({k:v for k,v in report.items() if k in ("points","applied","failed","internalDecisionErrors")}))

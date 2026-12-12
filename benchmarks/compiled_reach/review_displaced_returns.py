"""Check the fetched continuations using original traces, manifests and replay traffic."""
from collections import Counter
from pathlib import Path
import json
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.contextual_search.fork_origins import packets
from benchmarks.submission_composition.study import read,save,sha


def main():
    file=ROOT/"benchmarks/plans/sketch5-displaced-policy-returns-2026-11-18-v1.json"
    p=read(file);out=ROOT/p["output"]
    assert p==read(out/"protocol.json") and not (out/"failure.json").exists()
    pins=read(out/"pins.json")
    for k,v in {**p["hashes"],**p["remoteHashes"]}.items():assert pins[k]==v
    local={k:v for k,v in pins.items() if (ROOT/k).is_file()}
    assert all(sha(ROOT/k)==v for k,v in local.items())
    remote=read(out/"review.json")
    # The observer here uses a different checkout path. Translate only the
    # absolute payload path in the actor command check by verifying its suffix
    # below; use the path-independent private traffic checker on every branch.
    from benchmarks.branch_iteration.audit_planner_returns import wire_check
    counts=Counter();telemetry=Counter(); tallies={}; by_game={}
    for j in p["jobs"]:
        c=p["cases"][str(j["parent"])]
        folder=out/f"branch-{j['index']:04d}"
        result=read(folder/"result.json");counts.update(wire_check(p,out,j))
        k=(j["parent"],j["opponent"],j["repeat"])
        assert by_game.setdefault(k,result["receipt"])==result["receipt"]
        values={"1-0":float(c["side"]=="white"),"0-1":float(c["side"]=="black"),"1/2-1/2":.5}
        tallies[k,j["action"]]=values[result["result"]]
        for seat in ("black","white"):
            focal=seat==c["side"]
            if focal:
                cmd=read(folder/seat/"command.json")
                assert Path(cmd[cmd.index("--payload")+1]).as_posix().endswith("/"+p["focalPayload"])
                assert read(folder/seat/"metrics.launch.json")["candidate"]=="Fogitos Memory Growth 128 RC4"
            for direction,data in packets(folder/seat):
                if direction=="output" and "row" in data:
                    row=data["row"];prefix="focal" if focal else "defender"
                    telemetry[prefix+"Decisions"]+=1
                    telemetry[prefix+"LoggedErrors"]+=bool(row.get("error"))
                    telemetry[prefix+"OverBudget50ms"]+=row["decisionSeconds"]>row["budgetSeconds"]+.05
                    telemetry[prefix+"GuardIncomplete"]+=bool(row.get("guardIncomplete"))
    for c in remote["positions"]:
        for op,r in c["scores"].items():
            assert r["pairs"]==[[tallies[(c["index"],op,rep),a] for a in (0,1)] for rep in (0,1)]
    assert sum(counts.values())==remote["verifiedPlies"] and counts==remote["sources"]
    starts=read(out/"startups.json")
    assert starts["passed"] and starts["initializations"]==len(p["jobs"])*2 and starts["maximumConcurrentStartup"]==1
    review=dict(complete=len(p["jobs"]),localVerifiedFiles=len(local),remotePins=len(pins),
                terminalPlies=sum(counts.values()),cleanExits=starts["initializations"],telemetry=telemetry,
                protocol=sha(file),sourceReview=sha(out/"review.json"))
    target=ROOT/"results/local-displaced-policy-returns-review-2026-11-18-v1.json"
    if target.exists():assert read(target)==review
    else:save(target,review)
    print(json.dumps(review))

if __name__=="__main__":
    with compute_slot("independent audit of the RC4 terminal move pairs"):
        main()

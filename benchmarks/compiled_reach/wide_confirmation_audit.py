"""Recount every fresh game from the archived replay, launches, clocks and decision streams."""
from collections import Counter, defaultdict
from pathlib import Path
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
from benchmarks.compiled_reach import wide_matches as wide
from benchmarks.compiled_reach.wide_decision_review import review as decision_review
from benchmarks.continual_search.startup_admission import audit as admission
from benchmarks.search_value_checkpoint.review import interval
from benchmarks.submission_composition.study import read, save, sha


def audit(plan_path):
    plan=read(plan_path)
    out=ROOT/plan["output"]
    assert read(out/"protocol.json")==plan
    remote=read(out/"review.json")
    parent=sha(ROOT/plan["sourceArchive"])
    assert parent==remote["archive"]==sha(out/wide.ARCHIVE)==read(out/"qualification.json")["archive"]
    pins=read(out/"pins.json")
    for name,digest in {**plan["hashes"],**plan["remoteHashes"]}.items():
        assert pins[name]==digest and sha(ROOT/name)==digest,name
    roster=read(out/"roster.json")["bots"]
    paired=defaultdict(dict)
    wdl=Counter()
    safety=Counter()
    timing={}
    for spec in plan["games"]:
        folder=out/"wide"/spec["id"]/"game"
        assert read(folder/"spec.json")==spec
        game=read(folder/"summary.json")
        assert all(game[k]==v for k,v in spec.items())
        replay=read(folder/"replay.json")
        streams=[wide.prior.metrics(folder/(player+".jsonl")) for player in ("candidate","opponent")]
        with patch.object(wide.live,"strict_audit",wide.audit):
            checks=wide.live.audited_result(replay,streams,game,[roster["candidate"],roster["frozen"]],plan["clocks"][spec["stage"]])
        old=read(folder/"audit.json")
        assert old["passed"] and all(old[k]==v for k,v in checks.items())
        assert read(folder/"activation.json")==wide.activation(streams[0],"wide")
        wide.activation(streams[1],"release")
        sides=[spec["color"],"black" if spec["color"]=="white" else "white"]
        for role,side,arm,rows in zip(("candidate","opponent"),sides,("wide","release"),streams):
            assert read(folder/(role+".launch.json"))["candidate"]==replay[side]==plan["labels"][arm]
            key=spec["stage"],role
            agg=timing.setdefault(key,Counter())
            agg["turns"]+=len(rows)
            agg["full128"]+=sum(len(r["roots"])==128 for r in rows)
            agg["fullAt608"]+=sum(len(r["roots"])==128 and r["iterations"]>=608 for r in rows)
            agg["emergencies"]+=sum(r["source"]=="emergency" for r in rows)
        if spec["stage"]=="safety":
            safety["points"]+=game["score"]
            safety["games"]+=1
            continue
        pair=paired[spec["seed"]]
        assert spec["color"] not in pair
        pair[spec["color"]]=game["score"]
        wdl[{0:"losses",.5:"draws",1:"wins"}[game["score"]]]+=1
    assert len(paired)==50 and all(set(g)=={"white","black"} for g in paired.values())
    assert safety["games"]==4 and wdl==remote["wdl"]
    colors={c:sum(v[c] for v in paired.values()) for c in ("white","black")}
    ci=interval({n:sum(v.values())/2 for n,v in paired.items()})
    assert ci==remote["scoreInterval"] and colors==remote["byColor"] and sum(colors.values())==remote["points"]
    qualified=sum(colors.values())>=60 and ci["paired95"][0]>.5
    assert qualified==remote["eligibleForReplication"]
    admission_result=admission(sorted(out.glob("wide/*/game/startup-admission.jsonl")),plan["resources"]["startupSlots"])
    assert admission_result["initializations"]==208
    receipt=dict(qualified=qualified,wdl=wdl,points=sum(colors.values()),byColor=colors,scoreInterval=ci,
                 timing={"/".join(k):v for k,v in timing.items()},safety=safety,
                 auditedStarts=admission_result["initializations"],forfeits=0,archive=parent,reference=plan["v5Hash"])
    details=decision_review(out)
    save(out/"closed-decisions.json",details)
    save(out/"independent-review.json",receipt)
    print(receipt)
    print(details["sides"])


if __name__=="__main__":
    audit(Path(sys.argv[1]))

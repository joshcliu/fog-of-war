"""Verify live identities, clocks and solver work; reconstruct each last losing position."""
import json
from collections import Counter
from pathlib import Path
from statistics import median
import sys
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.compiled_reach import strata_matches as study
from benchmarks.compiled_reach import strata_native_build as native
from benchmarks.compiled_reach import clocked_strata as clocked
from benchmarks.continual_search.startup_admission import audit as startups
from benchmarks.leaf_learning.closed_review import final_decision
from benchmarks.submission_composition.study import read,save,sha


def review(plan):
    out=ROOT/plan["output"]
    remote=read(out/"review.json")
    if "sourceArchive" in plan:
        design=plan
        plan=read(out/"protocol.json")
        assert all(plan[k]==v for k,v in design.items() if k not in ("archives","remoteHashes"))
        assert all(plan["remoteHashes"][k]==v for k,v in design["remoteHashes"].items())
        assert sha(out/clocked.REFERENCE)==plan["lockedReference"]
        assert sha(out/clocked.ARCHIVE)==plan["lockedCandidate"]
        active=clocked.activation
        archive=clocked.ARCHIVE
    else:
        active=study.activation
        archive=native.ARCHIVE if "previousArchive" in plan else study.ARCHIVE
    assert read(out/"protocol.json")==plan and sha(out/archive)==remote["archive"]
    pins=read(out/"pins.json")
    assert all(pins[n]==h for n,h in {**plan["remoteHashes"],**plan["hashes"]}.items())
    for name,digest in pins.items():
        if (ROOT/name).is_file():
            assert sha(ROOT/name)==digest,name
    roster=read(out/"roster.json")["bots"]
    games=[]
    endings=[]
    colors=Counter()
    safety=Counter()
    searched={"wide":[],"release":[]}
    for spec in plan["games"]:
        folder=out/"wide"/spec["id"]/"game"
        game=read(folder/"summary.json")
        replay=read(folder/"replay.json")
        assert read(folder/"spec.json")==spec and all(game[k]==v for k,v in spec.items())
        rows=[study.prior.metrics(folder/(who+".jsonl")) for who in ("candidate","opponent")]
        with patch.object(study.live,"strict_audit",study.audit):
            audited=study.live.audited_result(replay,rows,game,[roster["candidate"],roster["frozen"]],plan["clocks"][spec["stage"]])
        saved=read(folder/"audit.json")
        assert saved["passed"] and all(saved[k]==v for k,v in audited.items())
        assert read(folder/"activation.json")==active(rows[0],"wide")
        active(rows[1],"release")
        colors_here=[spec["color"],"black" if spec["color"]=="white" else "white"]
        for idx,(role,arm) in enumerate([("candidate","wide"),("opponent","release")]):
            assert read(folder/(role+".launch.json"))["candidate"]==replay[colors_here[idx]]==plan["labels"][arm]
        games.append(game)
        if spec["stage"]=="safety":
            safety["points"]+=game["score"]
            safety["games"]+=1
            continue
        colors[colors_here[0]]+=game["score"]
        for arm,stream in zip(searched,rows):
            searched[arm].extend(stream)
        if game["reason"]=="King capturable":
            loser=int(game["score"]==1)
            e=final_decision(dict(spec,color=colors_here[loser]),replay["frames"],rows[loser][-1])
            e.update(loser=["candidate","parent"][loser],iterations=rows[loser][-1]["iterations"])
            endings.append(e)
    results=study.summary(plan,games)
    assert all(remote[k]==v for k,v in results.items())
    start=startups(sorted(out.glob("wide/*/game/startup-admission.jsonl")),plan["resources"]["startupSlots"])
    assert start["initializations"]==2*len(games)
    stats={}
    for arm,rows in searched.items():
        full=[r for r in rows if len(r["roots"])==128]
        stats[arm]=dict(decisions=len(rows),fullWidth=len(full),fullAt608=sum(r["iterations"]>=608 for r in full),
                        medianFullSeconds=median(r["decisionSeconds"] for r in full) if full else None,
                        clock32=sum((r.get("rootStrata") or {}).get("mode")=="clock32" for r in rows),
                        incompleteGuards=sum(r["guardIncomplete"] for r in rows),emergencies=sum(r["source"]=="emergency" for r in rows))
    records=[r["rootStrata"] for r in searched["wide"] if (r.get("rootStrata") or {}).get("mode")=="stratified"]
    stats["compression"]=dict(completed=len(records), medianCostMs=1000*median(s["seconds"] for s in records),
        medianClassesBefore=median(s["ordinaryClasses"] for s in records), medianClassesAfter=median(s["selectedClasses"] for s in records))
    receipt=dict(scores=results,safety=dict(safety),colors=dict(colors),stats=stats,endings=endings,startups=start["initializations"])
    dest=out/"independent-review.json"
    if dest.exists():assert read(dest)==receipt
    else:save(dest,receipt)
    print(json.dumps({k:v for k,v in receipt.items() if k!="endings"}))


if __name__=="__main__":
    review(read(sys.argv[1]))

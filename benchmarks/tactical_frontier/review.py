"""Reconstruct the checkpoint match table and audit every available private decision."""
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
from statistics import median
import sys
from zipfile import ZipFile

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.continual_search.startup_admission import audit as startup
from benchmarks.leaf_learning.closed_review import final_decision
from benchmarks.live_belief.study import audited_result
from benchmarks.search_value_checkpoint.review import interval
from benchmarks.search_value_checkpoint.study import metrics
from benchmarks.submission_composition.study import read,save,sha
from benchmarks.tactical_frontier.build import ARCHIVE
from benchmarks.tactical_frontier.study import activation,summarize


def review(path):
    p=read(path)
    out=ROOT/p["output"]
    assert read(out/"protocol.json")==p
    q=read(out/"qualification.json")
    assert q["fixtures"] and q["wire"]["original"]==q["wire"]["disabled"]
    with ZipFile(out/ARCHIVE) as z:
        assert hashlib.sha256(z.read("package-manifest.json")).hexdigest()==p["expectedPackageManifest"]
    assert sha(out/ARCHIVE)==q["archive"]
    pins=read(out/"pins.json")
    for k,v in {**p["hashes"],**p["remoteHashes"]}.items(): assert pins[k]==v
    for k,v in pins.items():
        if (ROOT/k).is_file(): assert sha(ROOT/k)==v,k
    records=[]; missing=[]; failed=[]; endings=[]; errors=[]; cells=defaultdict(Counter);scores=defaultdict(dict)
    direct_work=defaultdict(list)
    roster=read(out/"roster.json")["bots"]
    for spec in p["games"]:
        arm=spec["arm"]; op=spec["opponent"]
        folder=out/arm/spec["id"]/"game"
        if not (folder/"summary.json").exists():
            missing.append(spec["id"])
            continue
        g=read(folder/"summary.json"); rp=read(folder/"replay.json")
        assert read(folder/"spec.json")==spec and all(g[k]==v for k,v in spec.items())
        assert rp[spec["color"]]==read(folder/"candidate.launch.json")["candidate"]==p["labels"][arm]
        records.append(g)
        group=[metrics(folder/(who+".jsonl")) for who in ("candidate","opponent")]
        for role,rows in zip(("candidate","opponent"),group):
            errors.extend(dict(game=spec["id"],role=role,ply=r.get("ply"),error=r["error"]) for r in rows if r.get("error"))
        cell=cells["/".join((spec["stage"],arm,op))]
        cell.update(games=1,points=g["score"] or 0,forfeits=int(g["failure"] is not None))
        if not (folder/"activation.json").exists():
            failed.append(spec["id"])
            continue
        results=audited_result(rp,group,g,[roster["candidate"],roster[op]],p["clocks"][spec["stage"]])
        assert results["retainedDeadlineEvents"]==read(folder/"audit.json")["retainedDeadlineEvents"]
        used=activation(group[0],arm)
        assert used==read(folder/"activation.json")
        if op=="frozen": activation(group[1],"release")
        cell.update(used)
        if spec["stage"]=="population":
            scores[arm,op][g["seed"],g["color"]]=g["score"]
            if arm=="frontier" and op=="frozen":
                for label, turns in zip(("frontier","release"), group):
                    direct_work[label].extend(turns)
            if arm=="frontier" and op=="frozen" and g["reason"]=="King capturable":
                i=int(g["score"])
                loser=spec["color"] if i==0 else ("black" if spec["color"]=="white" else "white")
                endings.append(dict(candidateScore=i,**final_decision(dict(spec,color=loser),rp["frames"],group[i][-1])))
    record=dict(archive=q["archive"], completed=len(records),missing=missing,failedAudits=failed,cells=cells,
                rawErrors=errors,terminalDecisions=endings)
    record["directWork"]={}
    for label,turns in direct_work.items():
        search=[r for r in turns if r["source"] in ("search","search_checkpoint")]
        record["directWork"][label]=dict(decisions=len(turns),searches=len(search),
            emptyBeliefs=sum(r["currentWorlds"]==0 for r in turns),
            substitutions=sum(r.get("tacticalFrontier",{}).get("replaced",0) for r in turns),
            turnsWithSubstitutions=sum(r.get("tacticalFrontier",{}).get("replaced",0)>0 for r in turns),
            medianSearchIterations=median(r["iterations"] for r in search) if search else None,
            medianSearchSeconds=median(r["decisionSeconds"] for r in search) if search else None)
    if not missing and not failed:
        actual=summarize(p,records)
        official=read(out/"review.json")
        assert all(official[k]==v for k,v in actual.items()) and official["failures"]==0 and official["games"]==len(records)
        n=startup(sorted(out.glob("*/*/game/startup-admission.jsonl")),p["resources"]["startupSlots"])["initializations"]
        assert n==2*len(records)
        direct=scores["frontier","frozen"]
        record.update(summary=actual,verifiedStarts=n,directInterval=interval({seed:(direct[seed,"white"]+direct[seed,"black"])/2 for seed,_ in direct}))
    else:
        assert (out/"failure.json").is_file()
    target=out/"independent-review.json"
    if target.exists(): assert read(target)==record
    else: save(target,record)
    print(json.dumps({k:v for k,v in record.items() if k in ("completed","failedAudits","summary","verifiedStarts","directInterval")}))


if __name__=="__main__":
    with compute_slot("independently replay Tactical Frontier checkpoint games"):
        review(Path(sys.argv[1]))

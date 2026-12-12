"""Seal the two population-planner moves before scoring recorded matched continuations."""
from collections import Counter,defaultdict
import json
from pathlib import Path
import sys
from time import monotonic

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import torch
from benchmarks.compute_slot import compute_slot
from benchmarks.plan_returns.population_reply_fit import PLAN
from benchmarks.submission_composition.study import read,save,sha
from research.population_world_search import PopulationSearch


def packet_at(spec, case):
    folder=ROOT/spec["discovery"]/case["id"]
    private=read(folder/(case["side"]+"-private.json"))
    source=ROOT/"results/sketch5-apprentice-world-search-2026-11-16-v1"/case["id"]/"game/actor.jsonl"
    with source.open() as stream:
        row=next(r for r in map(json.loads,stream) if r["ply"]==case["ply"])
    guard=row["kingGuard"]
    assert guard["completed"] and (guard["endpoint"],guard["digest"])==(row["endpoint"],row["digest"])
    assert case["actions"]==[row["learnedWorldSearch"]["original"],row["move"]]
    return dict(white=case["side"]=="white",views=private["observations"],own=private["ownMoves"],
                ply=case["ply"],native=case["actions"][0],source=row["source"],digest=row["digest"],
                counts=guard["counts"],values=guard["values"],roots=row["roots"])


def main():
    protocol=read(PLAN)
    folder=ROOT/"results"/protocol["id"]
    frozen=read(folder/"frozen.json")
    assert read(folder/"review.json")["passed"] and sha(PLAN)==frozen["protocol"]
    assert all(sha(folder/(k+".pt"))==v for k,v in frozen["checkpoints"].items())
    hero=ROOT/read(ROOT/protocol["parent"])["weights"]
    assert sha(hero)==frozen["parent"]
    study=ROOT/"results"/protocol["comparisons"]
    spec=read(study/"protocol.json")
    with compute_slot("seal population search first moves and compare actual continuations"):
        torch.set_num_threads(1)
        out=ROOT/"results/local-persistent-opponent-search-2026-11-16-v1"
        out.mkdir(exist_ok=False)
        players={k:PopulationSearch(hero,folder,protocol["population"],pooled=(k=="pooled")) for k in ("pooled","mixture")}
        predictions=[]
        for c in spec["cases"].values():
            packet=packet_at(spec,c)
            decisions={}
            for key,player in players.items():
                start=monotonic()
                result=player.choose(packet,c["actions"])
                if result.get("worlds",0)<4:
                    result.update(move=packet["native"],budgetFallback="fewer than four compatible worlds")
                decisions[key]=dict(**result,seconds=monotonic()-start)
            assert decisions["pooled"]["worlds"]==decisions["mixture"]["worlds"]
            predictions.append(dict(id=c["id"],index=c["index"],native=c["actions"][0],originalHybrid=c["actions"][1],decisions=decisions))
        save(out/"sealed.json",predictions)
        # Only this scoring stage opens the hidden outcome labels.
        scores=defaultdict(dict)
        for job in spec["jobs"]:
            c=spec["cases"][str(job["parent"])]
            row=read(study/f"branch-{job['index']:04d}"/"result.json")
            assert row["status"]=="complete" and row["job"]==job
            points={"1-0":float(c["side"]=="white"),"0-1":float(c["side"]=="black"),"1/2-1/2":.5}[row["result"]]
            key=c["actions"][job["action"]],job["repeat"]
            assert key not in scores[c["index"]]
            scores[c["index"]][key]=points
        totals=defaultdict(Counter)
        changed=Counter()
        for pred in read(out/"sealed.json"):
            c=spec["cases"][str(pred["index"])]
            actions={k:pred[k] for k in ("native","originalHybrid")}
            actions.update({k:v["move"] for k,v in pred["decisions"].items()})
            assert len(scores[c["index"]])==4
            for label,move in actions.items():
                totals[c["opponent"]][label]+=sum(scores[c["index"]][move,i] for i in (0,1))
            changed["mixtureVsPooled"]+=int(actions["mixture"]!=actions["pooled"])
            changed["mixtureVsNative"]+=int(actions["mixture"]!=actions["native"])
            changed["compared"]+=int(pred["decisions"]["mixture"].get("worlds",0)==4)
        passed=(all(t["mixture"]>=max(t["native"],t["pooled"]) for t in totals.values())
                and any(t["mixture"]>=max(t["native"],t["pooled"])+2 for t in totals.values()))
        report=dict(cases=len(predictions),returns=sum(len(v) for v in scores.values()),points=totals,
                    changed=changed,passed=passed,developmentOnly=True,sealedSha256=sha(out/"sealed.json"),
                    codeSha256=sha(ROOT/"research/population_world_search.py"),fitReviewSha256=sha(folder/"review.json"))
        save(out/"review.json",report)
        print(json.dumps(report))


if __name__=="__main__":
    main()

"""Score a private two-search decision on other independent native solves."""
from collections import Counter, defaultdict
from pathlib import Path
import json
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
import numpy as np
from benchmarks.branch_iteration.audit_planner_returns import viewrpc
from benchmarks.compute_slot import compute_slot
from benchmarks.correction_returns.branch import position
from benchmarks.submission_composition.study import read,save,sha
from referee import observation
from benchmarks.plan_returns.filter_fit import targets
from benchmarks.plan_returns.on_policy_distillation import opening_hash

PLAN=ROOT/"benchmarks/plans/native-ensemble-replication-2026-11-16-v1.json"


def first_reply(study,case,job):
    branch=study/f"branch-{job['index']:04d}"
    seat="white" if case["side"]=="black" else "black"
    for request,reply in viewrpc(branch/seat):
        if request.get("op")=="play":
            assert reply["ply"]==case["ply"]+1
            row=reply["row"]
            assert row["move"]==reply["move"] and row["move"] in reply["legal"]
            return dict(move=row["move"],view=reply["observation"],legal=reply["legal"],guard=row.get("kingGuard") or {},
                        source=row["source"],roots=row.get("roots",[]),worlds=row.get("currentWorlds"),
                        seed=job["seed"],clock=request["clock"])
    return None


def scores(row,keys):
    guard=row["guard"]
    if (row["source"] not in ("search","search_checkpoint") or not guard.get("completed")
            or any(k not in guard.get("values",{}) or guard.get("counts",{}).get(k,[0])[0]<=0 for k in keys)):
        return None
    values=[guard["values"][k] for k in keys]
    risk=[guard["counts"][k][1]/guard["counts"][k][0] for k in keys]
    assert np.isfinite(values+risk).all()
    return np.array(values),np.array(risk)


def select(reference,advisor):
    keys=[reference["move"],advisor["move"]]
    if keys[0]==keys[1]:
        return keys[0],"agreed"
    first,second=scores(reference,keys),scores(advisor,keys)
    if first is None or second is None or reference["guard"].get("changed") or advisor["guard"].get("changed"):
        return keys[0],"missing-or-guarded"
    if first[1][1]>first[1][0] or second[1][1]>second[1][0]:
        return keys[0],"sampled-risk"
    if first[0][1]+second[0][1]>first[0][0]+second[0][0]:
        return keys[1],"ensemble"
    return keys[0],"reference-value"


def main():
    protocol=read(PLAN)
    study=ROOT/"results"/protocol["source"]
    p=read(study/"protocol.json")
    assert read(study/"wire-review.json")["cleanExits"]==2*len(p["jobs"])
    with compute_slot("validate independent native tree votes on reserved search replicates"):
        out=ROOT/"results"/protocol["id"]
        out.mkdir(exist_ok=False)
        groups=defaultdict(dict)
        for j in p["jobs"]:
            if j["opponent"]=="release":
                groups[(j["parent"],j["action"])][j["repeat"]]=j
        replies={}
        choices=[]
        terminal=0
        for (parent,action),jobs in sorted(groups.items()):
            c=p["cases"][str(parent)]
            assert set(jobs)=={0,1,2,3} and len({j["seed"] for j in jobs.values()})==4
            rows=[first_reply(study,c,jobs[i]) for i in range(4)]
            if rows[0] is None:
                assert all(r is None for r in rows)
                terminal+=1
                continue
            assert all(r and r["view"]==rows[0]["view"] and r["legal"]==rows[0]["legal"] and r["clock"]==rows[0]["clock"] for r in rows)
            replies[parent,action]=rows
            for i in (0,2):
                reference,advisor=rows[i:i+2]
                selected,reason=select(reference,advisor)
                choices.append(dict(parent=parent,action=action,i=i,reference=reference["move"],advisor=advisor["move"],
                                    selected=selected,reason=reason,extraDistinctRoots=len(set(advisor["roots"])-set(reference["roots"])),
                                    differentPopulationSize=reference["worlds"]!=advisor["worlds"]))
        save(out/"choices.json",choices)
        reasons=Counter()
        feedback=[]
        for record in read(out/"choices.json"):
            i,parent,action=record["i"],record["parent"],record["action"]
            reasons[record["reason"]]+=1
            if record["reason"]!="ensemble":
                continue
            rows=replies[parent,action]
            keys=[record["reference"],record["selected"]]
            c=p["cases"][str(parent)]
            board,_,_,_=position(p,c)
            board.push_uci(c["actions"][action])
            assert observation(board,board.turn)==rows[i]["view"]
            danger=targets(board,[chess.Move.from_uci(k) for k in keys]).astype(int)
            values=[]
            returns=defaultdict(list)
            for j in ((i+2)%4,(i+3)%4):
                score=scores(rows[j],keys)
                if score is not None:
                    values.append(float(score[0][1]-score[0][0]))
                job=groups[parent,action][j]
                r=read(study/f"branch-{job['index']:04d}"/"result.json")
                assert r["job"]==job and r["status"]=="complete"
                pts=.5 if r["result"]=="1/2-1/2" else float((r["result"]=="1-0")==board.turn)
                returns[rows[j]["move"]].append(pts)
            prefix=read(ROOT/p["discovery"]/c["id"]/"prefix.json")
            feedback.append(dict(**record,opening=opening_hash([e["move"] for e in prefix]),exposures=danger.tolist(),
              heldUtility=float(np.mean(values)) if len(values)==2 else None,
              matchedReturns=[float(np.mean(returns[k])) for k in keys] if all(k in returns for k in keys) else None))
        save(out/"heldout.json",feedback)
        eligible=[r for r in feedback if r["heldUtility"] is not None]
        point=[r["matchedReturns"] for r in feedback if r["matchedReturns"]]
        gain=float(np.mean([r["heldUtility"] for r in eligible])) if eligible else None
        exposed=sum(r["exposures"]==[0,1] for r in feedback)
        avoided=sum(r["exposures"]==[1,0] for r in feedback)
        families=len({r["opening"] for r in eligible})
        result=dict(starts=len(groups),terminalBeforeDefender=terminal,folds=len(choices),reasons=reasons,
            scorable=len(eligible),distinctScorableOriginOpenings=families,meanHeldUtility=gain,
            introducedExposure=exposed,avoidedExposure=avoided,completeObservedMovePairs=len(point),
            observedPoints=np.sum(point,axis=0).tolist() if point else None,
            medianAdditionalRoots=float(np.median([r["extraDistinctRoots"] for r in choices])),
            changedPopulationSize=sum(r["differentPopulationSize"] for r in choices),
            passed=len(eligible)>=12 and families>=8 and gain>0 and exposed<=avoided,choiceDigest=sha(out/"choices.json"))
        save(out/"review.json",result)
        print(json.dumps(result))


if __name__=="__main__":
    main()

"""Grade probabilities and private proposals independently on the completed shadow games."""
from collections import Counter, defaultdict
import gzip
import json
from math import log
from pathlib import Path
from statistics import mean
import sys

from benchmarks.v6_risk_reconciliation.study import capturable, read, referee, shared
from benchmarks.v6_belief_parallel.playing import audit_replay


def metrics(pairs):
    return dict(n=len(pairs), observed=sum(y for p,y in pairs), meanForecast=mean(p for p,y in pairs),
                brier=mean((p-y)**2 for p,y in pairs),
                logLoss=mean(-log(max(1e-6,p if y else 1-p)) for p,y in pairs))


def audit(root):
    protocol=read(root/"protocol.json")
    roster=read(root/"diagnostic-fixtures.json")
    registered=protocol["stages"]["diagnostic"]
    assert len(roster)==len({(s["seed"],s["color"]) for s in roster})==24
    assert {s["seed"] for s in roster}==set(range(registered["firstSeed"],registered["firstSeed"]+12))
    assert shared.sha(root/"brain")==read(root/"build.json")["binary"]
    changes=[]; by_model=defaultdict(list); endings=[]; points=0.; complete=expired=0
    for spec in roster:
        folder=root/"diagnostic"/spec["id"]
        assert read(folder/"spec.json")==spec
        receipt=read(folder/"receipt.json");assert receipt["clock"]==[180,2]
        with gzip.open(folder/"replay.json.gz","rt") as f:game=json.load(f)
        audit_replay(game,[180,2])
        seat=spec["color"];white=seat=="white";assert not game.get("failedSide")
        win="1-0" if white else "0-1"
        score=.5 if game["result"]=="1/2-1/2" else float(game["result"]==win)
        assert score==read(folder/"score.json")["points"];points+=score
        for i,name in enumerate(("white","black")):
            argv=receipt["commands"][i]
            assert int(argv[argv.index("--seed")+1])==spec[name+"Seed"]
            assert argv[argv.index("--brain")+1].endswith("/"+(protocol["output"]+"/brain" if name==seat else protocol["reserveBrain"]))
            assert ("FOW_RISK_RECONCILE=shadow" in argv)==(name==seat)
        with gzip.open(folder/(seat+".jsonl.gz"),"rt") as f:trace={r["decision"]:r for r in map(json.loads,f)}
        board=referee.FowBoard();counts=Counter([referee.position_key(board)])
        for ply,frame in enumerate(game["frames"][1:]):
            if board.turn==white:
                row=trace.get(1+ply//2,{})
                assert not row or row["move"]==frame["move"]
                if row.get("riskExpired"):expired+=1
                if row.get("riskComplete"):
                    complete+=1
                    orig=row["riskNative"];prop=row["riskProposal"]
                    assert orig==frame["move"]
                    truth=capturable(board,counts,board.parse_uci(orig))
                    for model in ("Tree","Survey"):
                        by_model["played"+model].append((row["riskNative"+model],int(truth)))
                    if truth:endings.append(dict(id=spec["id"],ply=ply,move=orig,tree=row["riskNativeTree"],survey=row["riskNativeSurvey"]))
                    if orig!=prop:
                        unsafe=capturable(board,counts,board.parse_uci(prop))
                        for model in ("Tree","Survey"):
                            by_model["proposed"+model].append((row["riskAlternative"+model],int(unsafe)))
                        changes.append(dict(id=spec["id"],ply=ply,native=orig,proposal=prop,originalLoss=truth,proposedLoss=unsafe,
                            nativeTree=row["riskNativeTree"],nativeSurvey=row["riskNativeSurvey"],
                            alternativeTree=row["riskAlternativeTree"],alternativeSurvey=row["riskAlternativeSurvey"]))
            board.push(board.parse_uci(frame["move"]));counts[referee.position_key(board)]+=1
    ref=read(root/"result.json")["result"]["arms"]["shadow"]
    assert points==ref["points"] and complete==ref["complete"] and expired==ref["expired"]
    assert len(changes)==ref["changed"] and len({r["id"] for r in changes})==ref["changedGames"]
    assert sum(r["originalLoss"] and not r["proposedLoss"] for r in changes)==ref["saved"]
    assert sum(r["proposedLoss"] and not r["originalLoss"] for r in changes)==ref["introduced"]
    bad=[r for r in changes if r["proposedLoss"] and not r["originalLoss"]]
    return dict(points=points,complete=complete,expired=expired,graded={k:metrics(v) for k,v in by_model.items()},
                changed=changes,lossesWithCompletedCheck=endings,
                harmfulGames=len({r["id"] for r in bad}),harmfulWithLowerSurveyRisk=sum(r["alternativeSurvey"]<r["alternativeTree"] for r in bad))


if __name__=="__main__":
    out=Path(sys.argv[1]);summary=audit(out)
    with (out/"independent-audit.json").open("x") as f:json.dump(summary,f,indent=2);f.write("\n")
    print(json.dumps(summary["graded"]))

"""Attribute first-move failures with actual-board and cross-replicate actual-reply oracles."""
from collections import defaultdict
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import numpy as np
from referee import fow_moves,observation,position_key
from benchmarks.branch_iteration.native_planner_agreement import paired_interval
from benchmarks.compute_slot import compute_slot
from benchmarks.correction_returns.branch import position
from benchmarks.plan_returns.native_response_study import cohorts,checkpoint
from benchmarks.submission_composition.study import read,save,sha
from research.full_menu_player import private_view
from research.native_response_search import Sightings, private_features, payoff, search

PROTOCOL=ROOT/"benchmarks/plans/native-response-information-audit-2026-11-16-v1.json"


def observation_value(board,counts,state,side,first,reply,model,points):
    b=board.copy(stack=False)
    ledger=counts.copy()
    value=None
    for move in (first,reply):
        if move is None:
            assert value is not None
            break
        assert value is None and move in {m.uci() for m in fow_moves(b)}
        b.push_uci(move)
        ledger[position_key(b)]+=1
        value=payoff(b,ledger,side)
        if value is None:
            view=private_view(observation(b,side),side)
            state=state.updated(view)
    if value is not None:
        assert value==points
        return value
    return float(model.values(private_features(view,state)))


def panel(label,plan,source,model):
    root=ROOT/plan["output"]
    assert read(root/"wire-review.json")["cleanExits"]==2*len(plan["jobs"])
    terminals={}
    for j in plan["jobs"]:
        folder=root/f"branch-{j['index']:04d}"
        r=read(folder/"result.json")
        assert r["job"]==j and r["status"]=="complete"
        case=plan["cases"][str(j["parent"])]
        action=case["actions"][j["action"]]
        with (folder/"moves.jsonl").open() as stream:
            forced=json.loads(next(stream))["move"]
            line=next(stream,None)
            reply=json.loads(line)["move"] if line else None
        assert forced==action and r["result"] in ("1-0","0-1","1/2-1/2")
        score=.5 if r["result"]=="1/2-1/2" else float((r["result"]=="1-0")==(case["side"]=="white"))
        key=case["index"],j["opponent"],j["repeat"],action
        assert key not in terminals
        terminals[key]=(score,reply)
    report=defaultdict(list)
    totals=defaultdict(lambda:defaultdict(float))
    diff=defaultdict(lambda:defaultdict(list))
    replies=defaultdict(list)
    nrep=plan["repeats"]
    for c in plan["cases"].values():
        rec=read(source/label/(c["id"]+".json"))
        actions=rec["actions"]
        board,counts,_,private=position(plan,c)
        side=board.turn
        state=Sightings.initial()
        for view in private[c["side"]]["observations"]:
            state=state.updated(private_view(view,side))
        exact,_,_=search([board],actions,state,side,model,np.random.default_rng(195890003+c["index"]))
        true_choice=actions[int(np.argmax(exact[1]))]
        for opp in plan["opponents"]:
            outcome=np.empty((nrep,len(actions)))
            value=np.empty_like(outcome)
            next_moves=[]
            for i in range(nrep):
                moves=[]
                for k,action in enumerate(actions):
                    score,reply=terminals[c["index"],opp,i,action]
                    outcome[i,k]=score
                    value[i,k]=observation_value(board,counts,state,side,action,reply,model,score)
                    if reply is not None:
                        replies[opp].append(rec["replyMass"][action].get(reply,[0.,0.]))
                    moves.append(reply)
                next_moves.append(moves)
            selected=defaultdict(list)
            scores=defaultdict(list)
            for i in range(nrep):
                other=(np.arange(nrep)<nrep//2)!=(i<nrep//2)
                arms=dict(native=rec["native"],sampledWorlds=rec["first"]["integrated"],trueBoard=true_choice,
                          observedReply=actions[int(np.argmax(value[other].mean(0)))],
                          otherOutcomes=actions[int(np.argmax(outcome[other].mean(0)))])
                for arm,a in arms.items():
                    selected[arm].append(a)
                    scores[arm].append(float(outcome[i,actions.index(a)]))
            for arm,values in scores.items():
                totals[opp][arm]+=sum(values)
                diff[opp][arm].append((c["originSeed"],np.mean(values)-np.mean(scores["native"])))
            report[opp].append(dict(id=c["id"],actions=actions,selected=selected,points={k:sum(v) for k,v in scores.items()},
                                    modeled=rec["values"][1],truthForecast=exact[1].tolist(),knownReplyValues=value.tolist(),
                                    terminal=outcome.tolist(),observedReplies=next_moves))
    summary={}
    for opp,rows in report.items():
        probs=np.array(replies[opp]); supported=probs[:,0]>0
        assert np.array_equal(supported,probs[:,1]>0)
        summary[opp]=dict(denominator=len(rows)*nrep,points=totals[opp],paired95={arm:paired_interval(vals) for arm,vals in diff[opp].items()},
                          observedReplies=len(probs),inSampledSupport=int(np.sum(supported)),
                          conditionalNll=(-np.log(probs[supported]).mean(0)).tolist(),meanObservedMass=probs.mean(0).tolist())
    return report,summary


def main():
    p=read(PROTOCOL); source=ROOT/p["source"];out=ROOT/p["output"]
    with compute_slot("audit modeled replies and terminal advantage on real private histories"):
        out.mkdir(exist_ok=False)
        model=checkpoint(source/"checkpoint.npz")
        summary={}
        for label,(study,_) in cohorts().items():
            rows,summary[label]=panel(label,study,source,model)
            save(out/(label+".json"),rows)
        save(out/"review.json",dict(summary=summary,protocol=sha(PROTOCOL),model=sha(source/"checkpoint.npz"),
                                    choices=sha(source/"sealed.json"),runner=sha(Path(__file__))))
        print(json.dumps(summary))


if __name__=="__main__":
    main()

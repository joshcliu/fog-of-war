"""Check that recognizable styles actually justify different allocation strategies."""
from collections import Counter
from math import log
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,sha
from benchmarks.checkpoint_routing.study import transcript, payoff, freeze
from benchmarks.checkpoint_routing.expert import prediction, OPPONENTS

PLAN=Path(__file__).with_name("search_routing_design.json")
OUT=ROOT/"results"/read(PLAN)["id"]


def seats(study,arm):
    folder=ROOT/"results"/study
    assert (folder/"independent-review.json").is_file()
    chosen={}
    for g in read(folder/"protocol.json")["games"]:
        if g["arm"]==arm and g["stage"]=="population" and g["opponent"] in OPPONENTS:
            path=folder/arm/g["id"]/"game"
            assert read(path/"audit.json")["passed"] and read(path/"spec.json")==g
            chosen[g["seed"],g["color"],g["opponent"]]=path
    assert len(chosen)==72
    return chosen


def run():
    train=seats("sketch5-tactical-frontier-matched-parent-2026-11-16-v1","live")
    tactical=seats("sketch5-tactical-frontier-2026-11-16-rc1","frontier")
    test=seats("sketch5-live-belief-checkpoint-2026-11-16-rc1-package2","live")
    assert train.keys()==tactical.keys() and {s for s,_,_ in train}.isdisjoint(s for s,_,_ in test)
    examples=[]; delta=Counter()
    for k,p in sorted(train.items()):
        s,side,op=k
        opening=transcript(p,side)
        if opening:
            examples.append(dict(side=side,op=op,opening=opening))
        delta[op]+=payoff(tactical[k])-payoff(p)
    fit=dict(examples=examples,gains={o:delta[o]/28 for o in OPPONENTS})
    freeze(OUT/"model.json",fit)
    decisions=[]
    for k,p in sorted(test.items()):
        s,side,op=k; opening=transcript(p,side)
        q=prediction(opening,side,fit) if opening else dict(route="live",probabilities=dict.fromkeys(OPPONENTS,1/3),expectedGain=0.)
        decisions.append(dict(source=str(p.relative_to(ROOT)),available=bool(opening),**q))
    freeze(OUT/"forecasts.json",decisions)
    by_op={op:Counter() for op in OPPONENTS}; logs=Counter();correct=Counter()
    for (s,side,op), row in zip(sorted(test),read(OUT/"forecasts.json"),strict=True):
        by_op[op][row["route"]]+=1
        probs=row["probabilities"]
        logs[op]-=log(probs[op])
        tied=[o for o in OPPONENTS if probs[o]==max(probs.values())]
        correct[op]+=(op in tied)/len(tied)
    loss=sum(logs.values())/len(test)
    routes=sum(by_op.values(),Counter())
    pass_gate=(loss<log(3) and by_op["frozen"]["tactical"]>=4 and min(routes[k] for k in ("tactical","live"))>=4
               and all(by_op["frozen"]["tactical"]>by_op[o]["tactical"] for o in ("auxiliary","misty-opening")))
    confusion={op:Counter() for op in OPPONENTS}
    for (_,_,op),row in zip(sorted(test),decisions,strict=True):
        probs=row["probabilities"]
        winning=[o for o in OPPONENTS if probs[o]==max(probs.values())]
        for o in winning: confusion[op][o]+=1/len(winning)
    review=dict(games=len(decisions),available=sum(x["available"] for x in decisions),trainingGains=delta,
                logLoss=loss,baseline=log(3),fractionalAccuracy=sum(correct.values())/len(test),
                confusion=confusion,routes=by_op,passed=pass_gate,model=sha(OUT/"model.json"),
                forecasts=sha(OUT/"forecasts.json"),design=sha(PLAN),code=sha(Path(__file__).with_name("expert.py")))
    freeze(OUT/"review.json",review)
    print(review)


if __name__=="__main__":
    with compute_slot(read(PLAN)["id"]):
        run()

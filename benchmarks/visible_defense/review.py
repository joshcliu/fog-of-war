"""Independently replay the sealed matches and measure activation, timing and paired score."""
from collections import Counter, defaultdict
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.continual_search.startup_admission import audit as startup_audit
from benchmarks.leaf_learning.closed_review import final_decision
from benchmarks.misty_goal_roster.match import closed_audit
from benchmarks.search_value_checkpoint.review import interval
from benchmarks.search_value_checkpoint.study import metrics
from benchmarks.submission_composition.study import read,save,sha
from benchmarks.visible_defense.native import ARCHIVE
from benchmarks.visible_defense.study import activation,summary


def review(path):
    p=read(path)
    root=ROOT/p["output"]
    official=read(root/"review.json")
    assert p==read(root/"protocol.json") and sha(root/ARCHIVE)==official["archive"]==read(root/"qualification.json")["archive"]
    pins=read(root/"pins.json")
    for n,h in {**p["hashes"],**p["remoteHashes"]}.items(): assert pins[n]==h,n
    verified=0
    for n,h in pins.items():
        if (ROOT/n).is_file():
            assert sha(ROOT/n)==h,n
            verified+=1
    stages=defaultdict(Counter)
    rates=defaultdict(dict)
    losses=[]
    wins=[]
    rows=[]
    roster=read(root/"roster.json")["bots"]
    for s in p["games"]:
        stage,arm,op,color=(s[k] for k in ("stage","arm","opponent","color"))
        d=root/arm/s["id"]/"game"
        g=read(d/"summary.json")
        assert read(d/"spec.json")==s and all(g[k]==v for k,v in s.items()) and read(d/"audit.json")["passed"]
        rp=read(d/"replay.json")
        a,b=[metrics(d/(k+".jsonl")) for k in ("candidate","opponent")]
        assert rp[color]==p["labels"][arm]==read(d/"candidate.launch.json")["candidate"]
        if op=="frozen":
            assert read(d/"opponent.launch.json")["candidate"]==p["labels"]["release"]
            activation(b,"release")
        closed_audit(rp,[a,b],g,[roster["candidate"],roster[op]],p["clocks"][stage])
        active=activation(a,arm)
        assert active==read(d/"activation.json")
        tot=stages["/".join((stage,arm,op))]
        tot.update(active)
        score=g["score"]
        tot.update({{1:"wins",0:"losses",.5:"draws"}[score]:1,color+"Points":score,
                    "points":score,"games":1,g["reason"]:1,
                    "iterations":sum(row["iterations"] or 0 for row in a),
                    "seconds":sum(row["decisionSeconds"] for row in a)})
        rows.append(g)
        if stage=="population":
            rates[(arm,op)][(s["seed"],color)]=score
        if stage=="population" and arm=="visible" and g["reason"]=="King capturable" and op=="frozen":
            if score==0:
                losses.append(final_decision(s,rp["frames"],a[-1]))
            elif score==1:
                other=dict(s,color="black" if color=="white" else "white")
                wins.append(final_decision(other,rp["frames"],b[-1]))
    answer=summary(rows)
    assert all(official[k]==v for k,v in answer.items())
    def paired(first, second=None):
        if second is not None: assert first.keys()==second.keys()
        return interval({s:sum(first[s,c]-(second[s,c] if second else 0) for c in ("white","black"))/2
                         for s,c in first})
    audits=startup_audit(sorted(root.glob("*/*/game/startup-admission.jsonl")),p["resources"]["startupSlots"])
    assert audits["initializations"]==2*len(rows)==2*official["games"] and official["failures"]==0
    record=dict(**answer,stages=stages, games=len(rows), failures=0,processStarts=audits["initializations"],
                archive=official["archive"],localHashes=verified,remoteHashes=len(pins),plan=sha(path),
                rates={"/".join(k):paired(v) for k,v in rates.items()},
                changes={op:paired(rates["visible",op],rates[("slip" if op=="frozen" else "release"),op])
                         for op in ("frozen","auxiliary","misty-opening")},
                finalDecisionsInDirectLosses=losses,opponentDecisionsInDirectWins=wins)
    out=root/"independent-review.json"
    if out.is_file(): assert read(out)==record
    else: save(out,record)
    print({k:record[k] for k in ("games","failures","pointsOutOf24","eligibleForConfirmation","changes")})


if __name__=="__main__":
    with compute_slot("verify the frozen visible-defense matches"):
        review(Path(sys.argv[1]))

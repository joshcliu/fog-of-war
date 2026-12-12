"""Test whether the value of a search allocation persists across independent futures."""
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path
import random
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.paper_clock import study as shared
from benchmarks.v6_forced_pairs.family import opening_key
from benchmarks.v6_live_forks.study import points
from benchmarks.v6_live_forks.family import referee
from benchmarks.v6_search_allocation import game_study

ARMS=("native","leader","challenger")


def tag(repeat,mode):
    return "native" if repeat==0 and mode=="native" else f"r{repeat}-{mode}"


def crossfit(returns):
    """Choose on one pair of futures, score against every fixed arm on the other."""
    values=[0.,0.,0.]
    choices=[]
    for train,test in (((0,1),(2,3)),((2,3),(0,1))):
        selected=max(range(3),key=lambda j:sum(returns[i][j] for i in train))
        choices.append(ARMS[selected])
        for i in test:
            for j in range(3):
                values[j]+=(returns[i][selected]-returns[i][j])/4
    return values,choices


def analyze(out,plan):
    gains=defaultdict(list)
    all_rows=[]
    control=defaultdict(list)
    failures=Counter()
    integrity=True
    for s in plan["families"]:
        if s["stage"]!="terminal":continue
        d=out/s["id"]
        result=json.loads((d/"result.json").read_text())
        row=dict(id=s["id"],status=result["status"],side=s["side"],opponent=s["opponent"])
        all_rows.append(row)
        if result["status"]!="complete":
            # No intervention was possible. Its all-assigned point difference is zero.
            early=result.get("outcome")
            if early and early.get("failedSide"):failures["before enrollment: "+early["reason"]]+=1
            continue
        with gzip.open(d/"origin.json.gz","rt") as f:
            prefix=json.load(f)["trace"]
        family=opening_key([r["move"] for r in prefix])
        board=referee.FowBoard()
        for move in prefix:board.push(board.parse_uci(move["move"]))
        legal={m.uci() for m in referee.fow_moves(board)}
        assert int(not board.turn)==s["side"]
        arms={a["tag"]:a for a in result["arms"]}
        assert len(arms)==len(result["arms"])==16 and set(arms)=={t for _,t,_ in s["arms"]}
        scores=[]; aa=[]; activations=Counter()
        for r in range(4):
            stream={future for mode,t,future in s["arms"] if t in {tag(r,a) for a in (*ARMS,"repeat")}}
            assert len(stream)==1
            rr=[]
            for mode in (*ARMS,"repeat"):
                a=arms[tag(r,mode)]
                if not a.get("futureStreamsSynchronized") or a.get("choice") not in legal:
                    integrity=False
                result=a["outcome"]
                assert result["result"] in ("1-0","0-1","1/2-1/2")
                rr.append(points(result,s["side"]))
                if result["failedSide"]:failures[result["reason"]]+=1
                activations[mode]+=int(a.get("activated",0)>0)
            scores.append(rr[:3]);aa.append(rr[3]-rr[0])
        g, choices=crossfit(scores)
        gains[family].append(g);control[family].append(sum(aa)/4)
        row.update(opening=family,returns=scores,choices=choices,gains=g,active=dict(activations))
    groups=list(gains)
    if not groups:
        return dict(passed=False,reason="No enrolled opening",origins=all_rows)
    def mean(x):return sum(x)/len(x)
    family_gains=[[mean([v[i] for v in gains[k]]) for i in range(3)] for k in groups]
    point=[mean([v[i] for v in family_gains]) for i in range(3)]
    aa_values=[mean(control[k]) for k in groups]
    reps=5000
    rng=random.Random(1811497999)
    noise_samples=sum(abs(sum(rng.choice((-1,1))*a for a in aa_values))+1e-12>=abs(sum(aa_values)) for _ in range(reps))
    control_p=(1+noise_samples)/(1+reps)
    boots=[[],[],[]]
    for _ in range(reps):
        b=rng.choices(family_gains,k=len(groups))
        for j in range(3):boots[j].append(mean([v[j] for v in b]))
    lower=[sorted(b)[int(reps*.05/3)] for b in boots]
    applicable=[r for r in all_rows if "gains" in r]
    activation={a:sum(r["active"].get(a,0)>0 for r in applicable) for a in ARMS[1:]}
    passed=(integrity and len(applicable)>=40 and len(groups)>=24 and min(activation.values())*2>=len(applicable)
            and min(point)>=.02 and min(lower)>0. and control_p>=.05)
    return dict(passed=passed,integrity=integrity,assigned=len(all_rows),enrolled=len(applicable),distinctOpenings=len(groups),
                gainsVsFixed=dict(zip(ARMS,point)),simultaneousOneSided95Lower=dict(zip(ARMS,lower)),
                allAssignedGainVsNative=sum(r["gains"][0] for r in applicable)/len(all_rows),
                identicalArmSignFlipP=control_p,activeOrigins=activation,forfeits=dict(failures),origins=all_rows,
                interpretation="Within-origin repeatability; a fresh private-input training set is required even after a pass.")


def run(path,plan):
    out=ROOT/plan["output"]
    if out.exists():raise FileExistsError(out)
    gate=ROOT/plan["previousOutput"]
    evidence=json.loads((gate/"mechanism.json").read_text())
    if ((gate/"failure.json").exists() or not evidence["passed"]
        or shared.sha(gate/"protocol.json")!=plan["previousProtocolSha256"]):
        raise RuntimeError("Linux feasibility gate did not qualify this cohort")
    try:
        game_study.run(path,plan)
        shared.save(out/"signal.json",analyze(out,plan))
    except BaseException as error:
        if out.exists():shared.save(out/"failure.json",dict(error=repr(error)))
        raise


if __name__=="__main__":
    path=Path(sys.argv[1]).resolve()
    plan=json.loads(path.read_text())
    with compute_slot("v6 repeated allocation interventions"):
        run(path,plan)

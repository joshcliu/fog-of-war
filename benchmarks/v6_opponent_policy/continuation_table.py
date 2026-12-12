"""Finite-horizon private policy improvement from submitted-opponent match returns."""
from collections import Counter, defaultdict
import gzip
import hashlib
import json
from pathlib import Path
import random
import statistics
import sys

from benchmarks.v6_opening_search_memory.private_history_coverage import FROZEN, ROOT, TEST, TRAIN


def read_games(cohorts):
    games=[]
    for cohort in cohorts:
        panel=ROOT/f"results/sketch5-v6-{cohort}-2026-11-21-v1/match"
        files=sorted(panel.glob("control-*/spec.json"))
        assert len(files)==50
        for f in files:
            spec=json.loads(f.read_bytes())
            side=spec["color"]
            seat=int(side=="black")
            receipt=json.loads((f.parent/"receipt.json").read_bytes())
            cmd=receipt["commands"][1-seat]
            assert cmd[cmd.index("--brain")+1].endswith(FROZEN) and receipt["clock"]==[180,2]
            with gzip.open(f.parent/"replay.json.gz","rt") as stream:
                replay=json.load(stream)
            points={"1-0":int(side=="white"),"0-1":int(side=="black"),"1/2-1/2":.5}[replay["result"]]
            assert points==json.loads((f.parent/"score.json").read_bytes())["points"]
            decisions=[]
            events=[side]
            for i,(before,after) in enumerate(zip(replay["frames"],replay["frames"][1:])):
                if i>=12:
                    break
                events.append("o:"+before[side])
                if i%2==seat:
                    move=after["move"]
                    decisions.append((" ".join(events),move))
                    events.append("a:"+move)
            games.append((spec["seed"],side,points,decisions))
    return games


def panel(games):
    rows=[defaultdict(lambda:defaultdict(list)) for _ in range(6)]
    for seed,_,points,line in games:
        for turn,(key,move) in enumerate(line):
            nxt=line[turn+1][0] if turn+1<len(line) else None
            rows[turn][key][move].append((points,nxt,seed))
    return rows


def learn(rows):
    choices={}
    gains={}
    for turn in reversed(rows):
        for history,actions in turn.items():
            values={a:[p+gains.get(n,0.) for p,n,_ in obs] for a,obs in actions.items()}
            raw=[x for ls in values.values() for x in ls]
            base=statistics.mean(raw)
            eligible={}
            for a,returns in values.items():
                supporters={seed for _,_,seed in actions[a]}
                others={seed for b,obs in actions.items() if b!=a for _,_,seed in obs}
                if len(supporters)>=12 and len(others)>=12:
                    eligible[a]=(sum(returns)+12*base)/(len(returns)+12)
            best=min(eligible,key=lambda a:(-eligible[a],a)) if eligible else None
            gain=0.
            if best is not None and eligible[best]-base>=.05:
                gain=eligible[best]-base
                choices[history]=best
            # Downstream improvements are present even where the current action stays native.
            ordinary=statistics.mean(p for obs in actions.values() for p,_,_ in obs)
            gains[history]=base+gain-ordinary
    return choices


def evaluate(rows, choices, weights):
    gains={}
    totals={}
    supported=Counter()
    missed=Counter()
    for turn in reversed(range(6)):
        for history,actions in rows[turn].items():
            by_action={}
            for a,obs in actions.items():
                mass=sum(weights[s] for _,_,s in obs)
                if mass:
                    sums=sum(weights[s]*(p+gains.get(n,0.)) for p,n,s in obs)
                    raw=sum(weights[s]*p for p,_,s in obs)
                    by_action[a]=(mass,sums,raw)
            total=sum(x[0] for x in by_action.values())
            if total==0:
                continue
            policy_value=sum(x[1] for x in by_action.values())/total
            selected=choices.get(history)
            side=history.split(" ",1)[0]
            if selected and selected in by_action:
                count,returns,_=by_action[selected]
                policy_value=returns/count
                if len(by_action)>1:
                    supported[(side,turn+1)]+=1
            elif selected:
                missed[(side,turn+1)]+=1
            gains[history]=policy_value-sum(x[2] for x in by_action.values())/total
            if turn==0:
                totals[side]=gains[history]
    return totals, supported, missed


def run(out):
    out.mkdir(exist_ok=False)
    fit=read_games(TRAIN)
    policy=learn(panel(fit))
    table=out/"policy.json"
    table.write_text(json.dumps(policy,sort_keys=True,separators=(",",":"))+"\n")
    digest=hashlib.sha256(table.read_bytes()).hexdigest()
    choices=json.loads(table.read_text())
    test=read_games((*TEST,"phase-clock-50","white-opening-replication"))
    seeds=sorted({g[0] for g in test})
    assert {g[0] for g in fit}.isdisjoint(seeds) and len(fit)==400 and len(test)==200
    assert all(sum(g[0]==s for g in test)==2 for s in seeds)
    rows=panel(test)
    totals,supported,missed=evaluate(rows,choices,Counter(seeds))
    generator=random.Random(2291870100)
    scores=[]
    for _ in range(1000):
        v,_,_=evaluate(rows,choices,Counter(generator.choices(seeds,k=len(seeds))))
        scores.append(statistics.mean(v.values()))
    scores.sort()
    positive=all(any(s==side and t>1 for s,t in supported) and totals[side]>0 for side in ("white","black"))
    result=dict(training=len(fit),heldout=len(test),entries=len(policy),tableSha256=digest,
                empiricalGain=totals,average=statistics.mean(totals.values()),interval=[scores[24],scores[974]],
                supported={str(k):v for k,v in supported.items()},unsupported={str(k):v for k,v in missed.items()})
    result["passed"]=positive and result["average"]>=.08 and result["interval"][0]>0
    assert digest==hashlib.sha256(table.read_bytes()).hexdigest()
    (out/"result.json").write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps(result))


if __name__=="__main__":
    run(Path(sys.argv[1]))

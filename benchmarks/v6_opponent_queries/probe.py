"""Grade a private, frozen-source simulator as a model of an unseen opponent move."""
from collections import Counter, defaultdict
from functools import lru_cache
import gzip
import json
import math
from pathlib import Path
import random
import statistics
import subprocess
import sys
import time
from types import SimpleNamespace

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
import referee
from benchmarks.compute_slot import compute_slot
from benchmarks.v5_deadline_reserve.player import Worker, wire
from benchmarks.v6_counteropening.grade_routes import digest,load_roster,SOURCE
from benchmarks.v6_counteropening.learn import event
from benchmarks.v6_opening_rollouts.early_loss_review import fit_replies

OUT=ROOT/"results/local-v6-native-opponent-queries-2026-11-21-v1"

def save(name,data):
    with (OUT/name).open("x") as f:json.dump(data,f,indent=2,sort_keys=True);f.write("\n")

def plays(board,uci):
    child=board.copy(stack=False)
    child.push(chess.Move.from_uci(uci))
    return child

@lru_cache(maxsize=4096)
def compatible(side, packets):
    if not packets:
        return [(referee.FowBoard(),())]
    parents=compatible(side,packets[:-1])
    if parents is None:return None
    own,view=packets[-1]
    result=[]
    for b,path in parents:
        legal=[m.uci() for m in referee.fow_moves(b)]
        if own:assert own in legal and b.turn==side
        else:assert b.turn!=side
        for uci in ([own] if own else legal):
            child=plays(b,uci)
            if child.is_attacked_by(child.turn,child.king(not child.turn)):continue
            if referee.observation(child,side)!=view:continue
            if not referee.fow_moves(child):continue
            result.append((child,path+(uci,)))
            if len(result)>96:return None
    return result

def private_question(actions,responder):
    b=referee.FowBoard()
    hist="w" if responder else "b"
    queries=[]
    pending=[]
    actual="-"
    for ply in range(len(actions)+1):
        view=referee.observation(b,responder)
        hist=event(hist,"o",view)
        pending.append(view)
        if b.turn==responder:
            queries.append((actual,tuple(pending)))
            pending=[]
        if ply<len(actions):
            move=actions[ply]
            if b.turn==responder:
                actual=move
                hist=event(hist,"a",move)
            b=plays(b,move)
    assert b.turn==responder and not pending
    return hist,(responder,tuple(queries),tuple(sorted(m.uci() for m in referee.fow_moves(b))))

def enroll(games):
    questions={}
    targets=[]
    for g in games:
        actor=g.attacker
        side=actor=="white"
        packets=()
        for i,(before,after) in enumerate(zip(g.frames,g.frames[1:])):
            own=after["move"] if i%2==int(not side) else ""
            packets+=((own,after[actor]),)
            if own or not 2<=1+(i+1)//2<=4 or i+2>=len(g.frames):continue
            endpoints=compatible(side,packets)
            if not endpoints or len(endpoints)<2:continue
            parents={p[:-1] for _,p in endpoints}
            if len(parents)!=1:continue
            h,q=private_question(parents.pop(),not side)
            assert questions.setdefault(h,q)==q
            moves=sorted({p[-1] for _,p in endpoints})
            assert len(moves)==len(endpoints)
            targets.append(dict(game=g.name,seed=g.seed,actor=actor,depth=i+1,key=h,compatible=moves))
    return questions,targets

def query(binary,engine,question):
    responder,turns,menu=question
    total=Counter()
    start=time.monotonic()
    for s in range(2141450101,2141450105):
        args=SimpleNamespace(brain=str(binary),seed=s,rounds=8,engine=str(engine))
        w=Worker(args,"candidate","w" if responder else "b")
        try:
            for i,(actual,sights) in enumerate(turns,1):
                end=time.monotonic()+20.
                w.send(wire(i,actual,"-",180.,end,sights))
                r=w.read(end+.5)
                if r is None or r.get("choice") in (None,"-") or not r.get("strategy"):
                    raise RuntimeError(("Incomplete opening query",s,i,r))
                assert r["seq"]==i
            assert set(r["strategy"]).issubset(menu) and abs(sum(r["strategy"].values())-1)<1e-6
            for move,value in r["strategy"].items():total[move]+=value/4
        finally:w.close()
    return total,time.monotonic()-start

def condition(dist,allowed):
    total=sum(dist[m] for m in allowed)
    return {m:dist[m]/total for m in allowed}

def evaluate(predictions,games):
    family=defaultdict(list)
    seen=defaultdict(list)
    summary=Counter()
    bycolor=Counter()
    records=[]
    lookup={g.name:g for g in games}
    for r in predictions:
        target=lookup[r["game"]].frames[r["depth"]]["move"]
        base,model=r["prior"],r["forecast"]
        assert target in base
        gain=math.log(model[target]/base[target])
        family[r["seed"]].append(gain)
        seen[r["fittingCount"]>0].append(gain)
        summary["baselineCorrect"]+=int(min(base,key=lambda m:(-base[m],m))==target)
        summary["modelCorrect"]+=int(min(model,key=lambda m:(-model[m],m))==target)
        bycolor[r["actor"]]+=1
        records.append(dict(game=r["game"],depth=r["depth"],actual=target,gain=gain))
    effects=[statistics.mean(v) for v in family.values()]
    rng=random.Random(2141450199)
    draws=sorted(statistics.mean(rng.choices(effects,k=len(effects))) for _ in range(10000)) if effects else []
    average=statistics.mean(effects) if effects else None
    keys={r["key"] for r in predictions}
    return dict(decisions=len(predictions), distinctHistories=len(keys),families=len(family),byColor=bycolor,
                familyMeanNats=average,paired95=[draws[249],draws[9749]] if draws else None,topChoice=summary,
                unseenHistories=len({r["key"] for r in predictions if not r["fittingCount"]}),
                unseenDecisions=len(seen[False]),unseenMeanNats=statistics.mean(seen[False]) if seen[False] else None,
                qualifies=len(predictions)>=75 and len(effects)>=15 and len(keys)>=12 and average>=.10 and draws[249]>0),records

def main():
    with compute_slot("Validate simulated hidden replies from reconstructed opposing private histories"):
        OUT.mkdir(exist_ok=False)
        fitting=load_roster(False);panel=load_roster(True)
        assert not {r.seed for r in fitting}&{r.seed for r in panel}
        counts=fit_replies(fitting)
        questions,targets=enroll(panel)
        selected=sorted(questions)[:40]
        binary=OUT/"brain"
        engine=ROOT/"reference/assets/stockfish14"
        subprocess.run(["c++","-O3","-std=c++17","-pthread",str(SOURCE/"brain.cpp"),"-o",str(binary)],check=True)
        forecasts=[]
        costs={}
        for h in selected:
            q=questions[h];menu=q[-1]
            learned=counts.get(h,Counter())
            assert set(learned).issubset(menu)
            prior={m:(learned[m]+4/len(menu))/(learned.total()+4) for m in menu}
            native,costs[h]=query(binary,engine,q)
            mixture={m:(prior[m]+native[m])/2 for m in menu}
            for r in targets:
                if r["key"]==h:forecasts.append(dict(**r,fittingCount=learned.total(),prior=condition(prior,r["compatible"]),
                                                    forecast=condition(mixture,r["compatible"])))
        save("predictions.json",forecasts)
        report,labels=evaluate(forecasts,panel)
        save("labels.json",labels)
        report.update(queries=len(selected),medianSeconds=statistics.median(costs.values()) if costs else None,
                      declared=digest(Path(__file__).with_name("design.md").read_bytes()),source=digest(Path(__file__).read_bytes()),
                      forecastSha=digest((OUT/"predictions.json").read_bytes()),brain=digest(binary.read_bytes()),engine=digest(engine.read_bytes()))
        save("summary.json",report)
        print(json.dumps(report))

if __name__=="__main__":main()


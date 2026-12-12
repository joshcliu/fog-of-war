"""Fit strong-bot continuation values and seal private candidate forecasts before outcome review."""
from collections import Counter,defaultdict
from itertools import combinations
from pathlib import Path
import argparse
import json
import sys
import numpy as np

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
from referee import FowBoard,position_key
from uniform_random import ObservationTracker
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,sha,save
from reference.evaluator import Stockfish
from research.native_continuation_value import evaluate_actions,fit,predict
from research.observation_planner import compatible_boards


def moves_only(prefix):
    return tuple(x["move"] for x in prefix)


def position(prefix):
    b=FowBoard();reps=Counter({position_key(b):1})
    for step in moves_only(prefix):
        b.push_uci(step);reps[position_key(b)]+=1
    return b,reps


def get_engine(plan):
    e=Stockfish(ROOT/plan["engine"])
    original=e.engine.analyse
    def cold(board,*a,**kw):return original(board,*a,game=object(),**kw)
    e.engine.analyse=cold
    return e


def training(p,target,engine):
    reserved={moves_only(read(ROOT/target["discovery"]/c["id"]/"prefix.json"))[:12] for c in target["cases"].values()}
    rows=[];excluded=Counter();population=Counter()
    for study,split in p["train"]:
        folder=ROOT/"results"/study;protocol=read(folder/"protocol.json")
        jobs=defaultdict(list)
        for j in protocol["jobs"]:
            jobs[j["parent"]].append(j)
        for c in protocol["cases"].values():
            if c["split"]!=split:continue
            prefix=read(ROOT/protocol["discovery"]/c["id"]/"prefix.json")
            family=moves_only(prefix)[:12]
            if family in reserved:
                excluded[study]+=1
                continue
            b,reps=position(prefix);side=c["side"]=="white"
            features=evaluate_actions(b,c["actions"],side,engine,reps)
            scores=defaultdict(list)
            for j in jobs[c["index"]]:
                assert j["opponent"] in ("release","misty-resolve")
                r=read(folder/f"branch-{j['index']:04d}"/"result.json")
                assert r["job"]==j and r["status"]=="complete" and r["result"] in ("1-0","0-1","1/2-1/2")
                points=.5 if r["result"]=="1/2-1/2" else float((r["result"]=="1-0")==side)
                scores[j["opponent"],c["actions"][j["action"]]].append(points)
            parent=study+"/"+c["id"]
            assert set(scores)=={(opp,a) for opp in ("misty-resolve","release") for a in c["actions"]}
            for (opp,a),rewards in scores.items():
                rows.append(dict(parent=parent,family=family,opponent=opp,action=a,board=features[a],
                                 points=float(np.mean(rewards)),repeats=len(rewards)))
            population[study]+=1
    families=defaultdict(set);by_parent=Counter()
    for r in rows:
        families[r["family"]].add(r["parent"]);by_parent[r["parent"]]+=1
    for r in rows:
        r["weight"]=1./(len(families)*len(families[r["family"]])*by_parent[r["parent"]])
    return rows,dict(keptByStudy=dict(population),excludedOverlap=dict(excluded),openingFamilies=len(families),
                     statesAndDefenders=len(rows),terminalOutcomes=sum(r["repeats"] for r in rows))


def seal(p):
    out=ROOT/p["output"];out.mkdir(exist_ok=False)
    save(out/"protocol.json",p)
    for f,h in p["hashes"].items():assert sha(ROOT/f)==h,f
    save(out/"implementation.json",{str(f.relative_to(ROOT)):sha(f) for f in (Path(__file__).resolve(),ROOT/"research/native_continuation_value.py")})
    target=read(ROOT/p["targetProtocol"])
    specs={s["id"]:s for s in read(ROOT/p["sourceCases"])["cases"]}
    e=get_engine(p)
    try:
        rows,receipt=training(p,target,e)
        models={k:fit(rows,full) for k,full in (("calibrated",False),("fog",True))}
        save(out/"models.json",models);save(out/"fit.json",receipt)
        predictions={}
        diagnostic=[]
        for c in target["cases"].values():
            data=read(ROOT/target["discovery"]/c["id"]/(c["side"]+"-private.json"))
            side=c["side"]=="white";tracker=ObservationTracker(side)
            for i,view in enumerate(data["observations"]):
                tracker.observe(view)
                if str(i) in data["ownMoves"]:tracker.record_move(chess.Move.from_uci(data["ownMoves"][str(i)]))
            assert len(data["observations"])==c["ply"]+1
            menu=tuple(sorted(m.uci() for m in tracker.legal_moves()))
            source=ROOT/specs[c["id"]]["directory"]
            with (source/"opponent.jsonl").open() as stream:
                entry=next(x for x in map(json.loads,stream) if x["ply"]==c["ply"])
            roots,_=compatible_boards(entry["roots"],tracker.current,side,menu)
            assert roots and set(c["actions"])<=set(menu)
            features=[evaluate_actions(b,c["actions"],side,e) for b in roots]
            predictions[c["id"]]=dict(roots=len(roots),opponents={opp:{name:{a:float(np.mean([predict(m,f[a],opp) for f in features]))
                     for a in c["actions"]} for name,m in models.items()} for opp in target["opponents"]})
            diagnostic.append(c)
        save(out/"sealed-private-forecasts.json",predictions)
        # These factual scores are written only after every private prediction is on disk.
        truth={}
        for c in diagnostic:
            b,reps=position(read(ROOT/target["discovery"]/c["id"]/"prefix.json"))
            data=evaluate_actions(b,c["actions"],c["side"]=="white",e,reps)
            truth[c["id"]]={opp:{name:{a:predict(m,data[a],opp) for a in c["actions"]} for name,m in models.items()}
                             for opp in target["opponents"]}
        save(out/"factual-board-diagnostic.json",truth)
        print(json.dumps(dict(**receipt,privateOrigins=len(predictions),sealed=sha(out/"sealed-private-forecasts.json"))))
    finally:e.close()


def score(p):
    out=ROOT/p["output"];forecasts=read(out/"sealed-private-forecasts.json")
    target=read(ROOT/p["targetProtocol"]);base=ROOT/target["output"]
    review=read(base/"review.json")
    # Reconstruct outcomes from every registered branch and require its separate replay audit.
    assert read(base/"independent-review.json")==review
    assert review["distinctTerminalGames"]==len(target["jobs"])
    pay=defaultdict(list)
    for j in target["jobs"]:
        r=read(base/f"branch-{j['index']:04d}"/"result.json");assert r["status"]=="complete" and r["job"]==j
        c=target["cases"][str(j["parent"])]
        pts=.5 if r["result"]=="1/2-1/2" else float((r["result"]=="1-0")==(c["side"]=="white"))
        pay[c["id"],j["opponent"],c["actions"][j["action"]]].append(pts)
    groups=defaultdict(list);report={};passed=True
    for opp in target["opponents"]:
        errors=defaultdict(list);choice=Counter()
        for c in target["cases"].values():
            forecast=forecasts[c["id"]]["opponents"][opp]
            scores={}
            for a in c["actions"]:
                samples=pay[c["id"],opp,a];assert len(samples)==target["repeats"]
                scores[a]=float(np.mean(samples))
            choice["native"]+=scores[c["policy"]["native"]]
            for name,values in forecast.items():
                choice[name]+=scores[min(values,key=lambda a:(-values[a],a))]
                if len(scores)>1:
                    terms=[((values[a]-values[b])-(scores[a]-scores[b]))**2 for a,b in combinations(scores,2)]
                    errors[name].append(float(np.mean(terms)))
            if len(scores)>1:
                groups[c["originSeed"]].append(errors["fog"][-1]-errors["calibrated"][-1])
        mean={k:float(np.mean(v)) for k,v in errors.items()}
        report[opp]=dict(actionGapMSE=mean,originsWithChoice=len(errors["fog"]),pointsOutOfOrigins=dict(choice),
                         origins=len(target["cases"]))
        passed &= mean["fog"]<mean["calibrated"] and choice["fog"]>=choice["native"]
    values=list(groups.values());sums=np.array([sum(v) for v in values]);counts=np.array([len(v) for v in values])
    i=np.random.default_rng(134160122).integers(0,len(values),size=(10000,len(values)))
    bounds=np.quantile(sums[i].sum(1)/counts[i].sum(1),[.025,.975]).tolist()
    result=dict(opponents=report,paired95=bounds,passed=bool(passed and bounds[1]<0))
    save(out/"return-review.json",result);print(json.dumps(result))


if __name__=="__main__":
    ap=argparse.ArgumentParser();ap.add_argument("stage",choices=["seal","score"]);ap.add_argument("plan",type=Path)
    args=ap.parse_args();p=read(args.plan)
    with compute_slot(p["id"]+"-"+args.stage):
        (seal if args.stage=="seal" else score)(p)

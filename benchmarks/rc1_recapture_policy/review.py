"""Grade sealed Linux forecasts against actual private turns, replies and independent board sets."""
from collections import Counter,defaultdict
import gzip,json,math,sys
from pathlib import Path
from statistics import mean
import numpy as np
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.rc1_recapture_policy.model import features,predict,OUT
from benchmarks.rc1_recapture_policy.enroll import LINUX,index
from benchmarks.submission_composition.study import read,save,sha
from benchmarks.rc1_view_forecast.study import order,read_replay
import chess,referee

REMOTE=ROOT/"results"/LINUX
SIDES=("white","black")

def confidence(groups,field):
    # Resample each original seed with both colors intact; each game weighs equally.
    seeds=list(groups);rng=np.random.default_rng(92167108)
    draws=rng.integers(len(seeds),size=(5000,len(seeds)))
    totals=np.array([sum(g[field] for g in groups[s]) for s in seeds])
    counts=np.array([len(groups[s]) for s in seeds])
    return np.quantile(totals[draws].sum(axis=1)/counts[draws].sum(axis=1),[.025,.975]).tolist()

def panel(rows):
    per_game=defaultdict(list);per_seed=defaultdict(list)
    for row in rows:
        if "y" in row: per_game[row["game"]].append(row)
    for games in per_game.values():
        errors={k:mean((g[k]-g["y"])**2 for g in games) for k in ("nativeUniform","fullHead","nativeHead","uniformAvailability")}
        errors["delta"]=errors["nativeHead"]-errors["nativeUniform"]
        per_seed[games[0]["seed"]].append(errors)
    items=[e for seed in per_seed.values() for e in seed]
    scores={k:mean(e[k] for e in items) for k in items[0]}
    measured=[r for r in rows if "y" in r]
    taken=[r for r in measured if r["y"]]
    money=[r for r in measured if r["actualAvailable"]]
    return dict(games=len(per_game),actualReplyGames=len({r["game"] for r in measured if r["actualReply"]}),
        seeds=len(per_seed),turns=len(measured),censored=len(rows)-len(measured),
        choseSame=sum(r["choice"]==r["move"] for r in measured),actualAvailable=len(money),
        actualRecaptured=len(taken),hiddenCapturer=sum(bool(r["hiddenCapturer"]) for r in taken),
        possibleInFull=sum(r["uniformAvailability"]>0 for r in taken),
        possibleInSearch=sum(r["weightedAvailability"]>0 for r in taken),
        coveredSearchProbabilityPositive=sum(r["coveredProb"]>0 for r in taken),
        coveredProbabilityAboveHalf=sum(r["coveredProb"]>.5 for r in taken),
        meanAvailableUncoveredMass=mean(r["weightedAvailability"]-r["coveredMass"] for r in measured),
        zeroReach=sum(r["zeroReach"] for r in measured),scores=scores,interval=confidence(per_seed,"delta"))

def inspect():
    p=read(REMOTE/"protocol.json")
    assert p==read(ROOT/"benchmarks/plans"/(LINUX+".json"))
    for f,digest in (p["hashes"]|p["remoteHashes"]).items():
        if (ROOT/f).is_file() or f in p["hashes"]:assert sha(ROOT/f)==digest,f
    build=read(REMOTE/"build.json");assert sha(REMOTE/"brain")==build["binary"]
    assert all(sha(REMOTE/"native"/f)==digest for f,digest in build["sources"].items())
    seal=read(REMOTE/"sealed.json");assert seal["receipts"]==sha(REMOTE/"receipts.jsonl")
    jobs=list(map(json.loads,(REMOTE/"receipts.jsonl").read_text().splitlines()))
    assert len(jobs)==len({j["id"] for j in jobs})==seal["games"]==48
    lanes=set(map(tuple,read(REMOTE/"allocation.json")["lanes"]))
    assert all(len(l)==4 for l in lanes) and len(set().union(*lanes))==4*len(lanes)
    sources={r["id"]:r for r in read(OUT/"sources.json")}
    casebook={c["id"]:c for c in read(ROOT/p["packets"])}
    beta=read(OUT/"model.json")["weights"]["full"]
    predictions=[]
    for job in jobs:
        name=job["id"];d=REMOTE/"decisions"/name;c=casebook[name]
        assert c==read(d/"case.json") and job["ok"] and job["hash"]==sha(d/"sealed.json")
        assert tuple(read(d/"worker/command.json")["cpuLane"]) in lanes
        exe=read(d/"worker/execution.json");assert exe["returncode"]==0 and exe["peakProcessTreeRssBytes"]<=8*2**30
        result=read(d/"sealed.json");assert result["counts"]==[q["count"] for q in c["turns"]]
        assert [r["action"] for r in result["rows"]]==[q["action"] for q in c["turns"] if "action" in q]
        meta=sources[name];assert meta["side"]==c["side"]
        for trace in result["rows"]:
            record=trace["forecast"];turn=trace["turn"];q=c["turns"][turn-1]
            action=trace["action"];assert q["action"]==action
            out=dict(game=name,side=c["side"],panel=meta["panel"],seed=meta["seed"],turn=turn,choice=trace["chosen"],move=action)
            if record is None:
                predictions.append(dict(**out,censored="no reconstructed search"));continue
            assert record["roots"]>0 and record["positions"]==q["count"]
            mass=model=known=backfill=bare=0.
            for view,(w,u,s,k,uu) in record["views"].items():
                assert len(view)==64 and all(-1e-9<=v<=w+1e-9 for v in (u,s,k,uu)) and s<=k+1e-9
                x=features(view,c["side"]=="black",index(action[2:])); assert x is not None
                prob=predict(x,beta);mass+=w;model+=w*prob
                known+=s;backfill+=(w-k)*prob;bare+=uu
            assert math.isclose(mass,record["rootAvailability"],abs_tol=1e-8)
            assert -1e-9<=record["expandedMass"]<=record["policyMass"]+1e-9<=mass+2e-9
            predictions.append(dict(**out,weightedAvailability=mass,uniformAvailability=record["availableBoards"]/record["positions"],
              coveredMass=record["policyMass"],expandedMass=record["expandedMass"],coveredProb=known,zeroReach=record["zeroReach"],
              nativeUniform=known+bare,nativeHead=known+backfill,fullHead=model,worlds=record["positions"]))
    gold=OUT/"sealed-predictions.json";save(gold,predictions)
    # Only now open any future reply or referee state.
    rows=[]
    for r in predictions:
        if r.get("censored"):rows.append(r);continue
        m=sources[r["game"]];path=ROOT/m["dir"]/"replay.json.gz";assert sha(path)==m["digest"]
        g=read_replay(path);seat=SIDES.index(r["side"]);ply=2*(r["turn"]-1)+seat;frames=g["frames"]
        b=referee.FowBoard();counts=Counter({referee.position_key(b):1})
        for f in frames[1:ply+2]:
            move=b.parse_uci(f["move"]);assert move in referee.fow_moves(b);b.push(move);counts[referee.position_key(b)]+=1
        fr=frames[ply+1];assert fr["move"]==r["move"] and fr[SIDES[1-seat]]==referee.observation(b,b.turn)
        terminal=referee.outcome(b,counts);square=index(r["move"][2:])
        menu=[] if terminal else [a.uci() for a in referee.fow_moves(b) if a.to_square==square and b.is_capture(a)]
        if ply+2>=len(frames) and g.get("failedSide"):
            assert not terminal;rows.append(dict(**r,censored="forfeit before reply"));continue
        if terminal: assert ply+2==len(frames) and terminal==(g["result"],g["reason"])
        reply=frames[ply+2]["move"] if ply+2<len(frames) else None
        y=int(reply in menu)
        assert not (bool(menu) and r["uniformAvailability"]==0)
        assert not (not menu and r["uniformAvailability"]==1)
        hidden=bool(y and frames[ply][r["side"]][index(reply[:2])]=="?")
        rows.append(dict(**r,actualReply=reply,actualAvailable=bool(menu),y=y,hiddenCapturer=hidden))
    panels={k:panel([r for r in rows if r["panel"]==k]) for k in ("v5","historical")}
    gate=read(OUT/"public-holdout.json")["better"] and all(v["actualReplyGames"]>=12 and v["actualRecaptured"]>=5
         and v["scores"]["delta"]<=-.005 and v["interval"][1]<0 for v in panels.values())
    save(OUT/"graded.json",rows);save(OUT/"summary.json",dict(panels=panels,advance=gate,linuxSeal=sha(REMOTE/"sealed.json"),
         predictionHash=sha(gold),modelHash=sha(OUT/"model.json")))
    print(json.dumps(panels))
if __name__=="__main__":inspect()

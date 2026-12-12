"""Train a private native reply model and terminal critic, then join sealed search moves to played returns."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import sys
from time import perf_counter

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT),str(ROOT/"vendor/mit-starter")]

import chess
import numpy as np
from scipy.optimize import minimize
from scipy.special import expit
from uniform_random import ObservationTracker
from benchmarks.branch_iteration.multifidelity_worlds import archived_points, private_worlds
from benchmarks.compute_slot import compute_slot
from benchmarks.opponent_portfolio.rollout_opponent import RolloutOpponent
from benchmarks.submission_composition.study import read,save,sha
from research.full_menu_player import private_view
from research.native_response_search import (NativeResponseModel, REPLY_FEATURES, Sightings, move_keys,
                                          private_features, search)

PROTOCOL = ROOT/"benchmarks/plans/native-response-expectation-2026-11-16-v1.json"
SETTINGS = ROOT/"benchmarks/plans/local-native-planner-agreement-2026-11-16-v1.json"
TEACHERS = ROOT/"results/sketch5-private-teacher-2026-11-14-v2"
PRIOR = ROOT/read(ROOT/"benchmarks/plans/local-observation-planner-2026-11-15-v1.json")["model"]


@lru_cache(maxsize=1)
def prior():
    return RolloutOpponent(PRIOR)


def cohorts():
    settings = read(SETTINGS)
    return {k:(read(ROOT/settings[k][1]),{r["spec"]["id"]:r["spec"] for r in read(ROOT/settings[k][0])
                                         if r["status"]=="complete"}) for k in ("historical","fresh")}


def native_split():
    excluded = set()
    for plan,_ in cohorts().values():
        for c in plan["cases"].values():
            moves = read(ROOT/plan["discovery"]/c["id"]/"prefix.json")
            excluded.add(tuple(m["move"] for m in moves[:8]))
    data = {}
    counts = Counter()
    for r in sorted(read(TEACHERS/"collection.json")["results"],key=lambda r:r["spec"]["index"]):
        s = r["spec"]
        if s["split"]!="train" or s["opponent"]!="selfplay":
            continue
        if r["censored"] or r["reason"] not in ("King capturable","Threefold repetition","50-move rule","No legal moves"):
            counts["ineligibleEnd"] += 1
            continue
        folder = TEACHERS/f"game-{s['index']:04d}"
        g = read(folder/"referee.json")
        opening = tuple(g["moves"][:8])
        if len(opening)<8 or opening in excluded or opening in data:
            counts["short" if len(opening)<8 else "overlap" if opening in excluded else "duplicate"] += 1
            continue
        data[opening] = str(folder.relative_to(ROOT))
    groups = sorted(data,key=lambda o:hashlib.sha256(("195801101:"+" ".join(o)).encode()).digest())
    n = len(groups)
    assert n>=120
    train, val = int(.70*n),int(.85*n)
    return {s:[data[o] for o in rows] for s,rows in
            (("train",groups[:train]),("validation",groups[train:val]),("test",groups[val:]))},counts


def collect(folder):
    p=ROOT/folder
    g=read(p/"referee.json")
    receipt=read(p/"result.json")
    assert g["result"]==receipt["result"] and not g["censored"]
    rows=[]
    hashes={"referee.json":sha(p/"referee.json")}
    for color,white in (("white",True),("black",False)):
        filename=color+"-private.json"
        hashes[filename]=sha(p/filename)
        assert hashes[filename]==receipt["files"][filename]
        seat=read(p/filename)
        target=.5 if g["result"]=="1/2-1/2" else float((g["result"]=="1-0")==white)
        tracker=ObservationTracker(white)
        state=Sightings.initial()
        for ply,text in enumerate(seat["observations"]):
            assert text==g["frames"][ply][color]
            tracker.observe(text)
            v=private_view(text,white)
            state=state.updated(v)
            if str(ply) not in seat["ownMoves"]:
                continue
            played=seat["ownMoves"][str(ply)]
            menu=tuple(sorted(m.uci() for m in tracker.legal_moves()))
            assert played==g["moves"][ply] and set(menu)==set(seat["decisions"][str(ply)]["legal"])
            if ply>=8:
                public=prior().probabilities(text,menu,white,ply)
                keys=move_keys(text,white,menu,ply)
                logp=np.log([public[a] for a in menu])
                rows.append((keys.astype(np.int16), logp, menu.index(played),private_features(v,state),target,min(7,ply//16)))
            tracker.record_move(chess.Move.from_uci(played))
    assert rows
    return folder,rows,hashes


def arrays(games):
    rows=[row for g in games for row in g[1]]
    weight=np.concatenate([np.full(len(g[1]),1/len(g[1])/len(games)) for g in games])
    keys,base,chosen,features,y,phase=zip(*rows,strict=True)
    lengths=np.array([len(k) for k in keys])
    starts=np.r_[0,np.cumsum(lengths)[:-1]]
    return dict(keys=np.concatenate(keys),base=np.concatenate(base),pick=starts+np.array(chosen),
                x=np.array(features),y=np.array(y),phase=np.array(phase),w=weight,
                length=lengths,owner=np.repeat(np.arange(len(rows)),lengths),starts=starts)


def log_probs(d,w):
    logits=d["base"]+w[d["keys"]].sum(1)
    maxima=np.maximum.reduceat(logits,d["starts"])
    scaled=np.exp(logits-maxima[d["owner"]])
    denom=np.add.reduceat(scaled,d["starts"])
    return logits[d["pick"]]-maxima-np.log(denom), scaled/denom[d["owner"]]


def train(d):
    def policy(w):
        sel,probs=log_probs(d,w)
        err=probs*d["w"][d["owner"]]
        err[d["pick"]]-=d["w"]
        grad=sum(np.bincount(col,weights=err,minlength=len(w)) for col in d["keys"].T)
        return -sel@d["w"]+.0005*(w@w),grad+.001*w
    fit=minimize(policy,np.zeros(REPLY_FEATURES),jac=True,method="L-BFGS-B",options={"maxiter":80})
    x=d["x"];w=d["w"]
    center=w@x
    scale=np.sqrt(w@((x-center)**2)).clip(.10)
    z=np.column_stack((np.ones(len(x)),(x-center)/scale))
    def value(b):
        logits=z@b
        loss=np.logaddexp(0.,logits)-d["y"]*logits
        return loss@w+.0025*(b[1:]@b[1:]),z.T@((expit(logits)-d["y"])*w)+.005*np.r_[0.,b[1:]]
    crit=minimize(value,np.zeros(z.shape[1]),jac=True,method="L-BFGS-B",options={"maxiter":80})
    assert fit.success and crit.success,(fit.message,crit.message)
    baseline=(np.bincount(d["phase"],weights=w*d["y"],minlength=8)+.005)/(np.bincount(d["phase"],weights=w,minlength=8)+.01)
    return dict(reply=fit.x,value=crit.x,center=center,scale=scale,phase=baseline)


def assess(d,model,weights):
    logp,_=log_probs(d,weights["reply"])
    v=model.values(d["x"])
    w=d["w"];y=d["y"]
    return dict(decisions=len(y),originalNll=float(-w@d["base"][d["pick"]]),fittedNll=float(-w@logp),
                phaseBrier=float(w@((weights["phase"][d["phase"]]-y)**2)),fittedBrier=float(w@((v-y)**2)))


@lru_cache(maxsize=1)
def checkpoint(file):
    return NativeResponseModel(file,prior())


def decide(job):
    c,origin,trace,weights,seed=job
    worlds,excluded=private_worlds(origin,trace,c)
    side=c["side"]=="white"
    seat=read(origin)
    state=Sightings.initial()
    for v in seat["observations"]:
        state=state.updated(private_view(v,side))
    assert state.ply==c["ply"]
    native=c["policy"]["native"]
    actions=[native,*sorted(set(c["actions"])-{native})]
    model=checkpoint(weights)
    menu=tuple(sorted(m.uci() for m in __import__("referee").fow_moves(worlds[0])))
    _,direct=model.replies(seat["observations"][-1],side,menu,state.ply)
    start=perf_counter()
    v,masses,n=search(worlds,actions,state,side,model,np.random.default_rng(seed))
    elapsed=perf_counter()-start
    first={k:actions[np.argmax(x)] for k,x in zip(("public","integrated","sample"),v,strict=True)}
    first["direct"]=max(actions,key=lambda a:direct[menu.index(a)])
    return dict(id=c["id"],index=c["index"],family=c["originSeed"],native=native,actions=actions,first=first,
                values=v.tolist(),replyMass=masses,worlds=len(worlds),excluded=excluded,
                responseBranches=n,seconds=elapsed,privateHash=sha(origin),traceHash=sha(trace))


def main():
    protocol=read(PROTOCOL)
    out=ROOT/protocol["output"]
    with compute_slot("train and replay native response-expectation search"):
        out.mkdir(exist_ok=False)
        sources=[Path(__file__),ROOT/"research/native_response_search.py",PROTOCOL,PRIOR,
                 ROOT/"research/afterstate_geometry.py",SETTINGS,TEACHERS/"collection.json"]
        save(out/"inputs.json",{str(p.relative_to(ROOT)):sha(p) for p in sources})
        splits,excluded=native_split()
        save(out/"families.json",dict(splits=splits,excluded=excluded))
        datasets={};pins={}
        with ProcessPoolExecutor(max_workers=4) as pool:
            for split,files in splits.items():
                games=list(pool.map(collect,files,chunksize=2))
                datasets[split]=arrays(games)
                pins.update({folder:h for folder,_,h in games})
        save(out/"training-inputs.json",pins)
        weights=train(datasets["train"])
        wfile=out/"checkpoint.npz"
        with wfile.open("xb") as f:
            np.savez_compressed(f,**weights)
        model=checkpoint(wfile)
        offline={s:assess(d,model,weights) for s,d in datasets.items()}
        del datasets
        save(out/"offline.json",dict(metrics=offline,weights=sha(wfile)))
        print("Fitted frozen native models",offline,flush=True)
        all_rows={}
        for panel_idx,(label,(plan,specs)) in enumerate(cohorts().items()):
            jobs=[]
            for c in plan["cases"].values():
                path=ROOT/plan["discovery"]/c["id"]/(c["side"]+"-private.json")
                trace=ROOT/specs[c["id"]]["directory"]/"opponent.jsonl"
                jobs.append((c,path,trace,wfile,195830003+panel_idx*10000+c["index"]))
            with ProcessPoolExecutor(max_workers=4) as pool:
                rows=[]
                for row in pool.map(decide,jobs):
                    save(out/label/(row["id"]+".json"),row)
                    rows.append(row)
            all_rows[label]=rows,plan
        sealed={k:[dict(id=r["id"],native=r["native"],**r["first"]) for r in rows] for k,(rows,_) in all_rows.items()}
        save(out/"sealed.json",sealed)
        panels={}
        for label,(rows,plan) in all_rows.items():
            scores=archived_points(rows,plan)
            panels[label]=dict(scores=scores,positions=len(rows),changes=sum(r["native"]!=r["first"]["integrated"] for r in rows),
                               modeledReplies=sum(r["responseBranches"] for r in rows),
                               medianSeconds=float(np.median([r["seconds"] for r in rows])))
        offline_pass=all(m["originalNll"]-m["fittedNll"]>=.025 and m["fittedBrier"]<m["phaseBrier"]
                         for m in (offline["validation"],offline["test"]))
        archive_pass=(panels["fresh"]["changes"]>=4 and
                      all(r["points"]["integrated"]>max(r["points"][k] for k in ("public","sample","native"))
                          for r in panels["fresh"]["scores"].values()) and
                      sum(r["points"]["integrated"]-r["points"]["native"] for r in panels["historical"]["scores"].values())>=0)
        save(out/"review.json",dict(panels=panels,offlinePass=offline_pass,archivePass=archive_pass,
                                    eligibleForFreshGames=offline_pass and archive_pass,seal=sha(out/"sealed.json")))


if __name__=="__main__":
    main()

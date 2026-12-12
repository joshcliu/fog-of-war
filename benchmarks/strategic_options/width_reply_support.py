"""Within-position forecast comparison using each private sample's four disjoint quarters."""
from collections import Counter, defaultdict
from hashlib import sha256
from math import log
from pathlib import Path
from statistics import mean, median
import json
import sys
from time import monotonic

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import numpy as np
import torch
from referee import FowBoard,observation
from benchmarks.strategic_options.first_reply_study import FirstReply,LIB,WEIGHTS,compute_slot,read,save,sha
from benchmarks.strategic_options.history_plans import root_weights,tracker
from benchmarks.strategic_options.reply_beam import FAMILY,PARENT

DESIGN=Path(__file__).resolve().with_name("width-reply-support.json")


def digest(s):
    return sha256(s.encode()).hexdigest()


def pool_result(inst,roots,edge_rows,indices):
    fens=[roots[i] for i in indices]
    weights=root_weights(inst,fens)
    forecast=Counter();possible=set()
    total=0.
    for i,w in zip(indices,weights,strict=True):
        pair=edge_rows[i]
        if pair is None:continue
        proba,legal=pair
        total+=w
        possible.update(legal)
        for move,p in proba.items():forecast[move]+=w*p
    if total:
        for m in forecast:forecast[m]/=total
        assert abs(sum(forecast.values())-1)<1e-8
    return dict(p=dict(forecast),legal=sorted(possible))


def seal(out,config):
    src=ROOT/"results"/config["archive"]
    plan=read(src/"protocol.json")
    seeds=set();opening8=set()
    for dataset in read(FAMILY).values():
        for c in dataset:
            seeds.add(c["seed"]);opening8.add(c["opening"])
    for dataset in read(PARENT).values():
        if isinstance(dataset,list):
            for c in dataset:
                if not isinstance(c,dict) or "group" not in c:continue
                opening8.add(c["group"])
                if "spec" in c:seeds.add(c["spec"]["seed"])
    train=[g for g in read(ROOT/"results/sketch5-conditional-king-2026-11-17-v1/protocol.json")["games"] if g["split"]=="fit"]
    seeds.update(int(g["family"].rsplit("/",1)[1]) for g in train)
    opening16={g["opening"] for g in train}
    model=FirstReply(LIB,WEIGHTS);torch.set_num_threads(1)
    cases=[];counts=Counter();pins={}
    for game in plan["games"]:
        if game["stage"]!="population":continue
        counts["populationGames"]+=1
        if game["seed"] in seeds:
            counts["overlapSeed"]+=1;continue
        folder=src/game["arm"]/game["id"]/"game"
        frames=read(folder/"replay.json")["frames"]
        moves=[fr["move"] for fr in frames[1:17]]
        if digest(" ".join(moves[:8])) in opening8 or digest(" ".join(moves)) in opening16:
            counts["overlapOpening"]+=1;continue
        seat=game["color"];white=seat=="white"
        assert read(folder/"candidate.launch.json")["candidate"]==read(folder/"replay.json")[seat]
        inst=tracker(white);last=-1;windows=set()
        pins[str(folder.relative_to(ROOT))]={k:sha(folder/k) for k in ("candidate.launch.json","candidate.jsonl","replay.json")}
        with (folder/"candidate.jsonl").open() as f:
            for row in map(json.loads,f):
                ply=row["ply"]
                if ply>87:break
                for fr in frames[last+1:ply+1]:inst.observe(fr[seat])
                last=ply
                window=(ply-24)//32
                if window<0 or window in windows or row["source"] not in ("search","search_checkpoint") or row.get("error"):continue
                roots=row["roots"]
                if len(roots)!=128 or len(set(roots))!=128:continue
                view=frames[ply][seat];move=row["move"]
                assert ply%2==int(not white)
                assert all(observation(FowBoard(fen),white)==view for fen in roots)
                ordered=sorted(range(128),key=lambda i:digest(f'{game["id"]}/{ply}/quarter/{i}'))
                edges=[];cache={}
                start=monotonic()
                for fen in roots:
                    data=model.expand(fen,view,move)
                    if data is None:edges.append(None);continue
                    if isinstance(data,float):edges.append(({"terminal":1.},{"terminal"}));continue
                    _,views,rows=data
                    q=model.response(not white,views,rows,cache)
                    dist={r.move.decode():float((r.prior+v)*.5) for r,v in zip(rows,q,strict=True)}
                    edges.append((dist,set(dist)))
                quarter=[ordered[n:n+32] for n in range(0,128,32)]
                assert len(set.union(*map(set,quarter)))==128
                cases.append(dict(folder=str(folder.relative_to(ROOT)),seed=game["seed"],seat=seat,ply=ply,
                             move=move,belief=row["currentWorlds"],order=ordered,privateDigest=row["digest"],
                             wide=pool_result(inst,roots,edges,ordered),
                             narrow=[pool_result(inst,roots,edges,ix) for ix in quarter],
                             seconds=monotonic()-start))
                windows.add(window)
                if len(windows)==2:break
        counts["gamesWithChoices" if windows else "eligibleGamesWithoutFullWidth"]+=1
    save(out/"forecasts.json",dict(cases=cases,cohort=counts,inputHashes=pins,modelHash=sha(WEIGHTS),libraryHash=sha(LIB),designHash=sha(DESIGN)))


def measure(row,actual):
    dist=row["p"];p=dist.get(actual,0)
    return dict(logLoss=-log(max(1e-6,p)),top=float(bool(dist) and min(dist,key=lambda m:(-dist[m],m))==actual),
                supported=float(p>0),legal=float(actual in row["legal"]),actualMass=p)


def score(out):
    file=out/"forecasts.json";sealed=read(file);rows=[]
    for c in sealed["cases"]:
        folder=ROOT/c["folder"];frames=read(folder/"replay.json")["frames"]
        ply=c["ply"];seat=c["seat"]
        assert frames[ply+1]["move"]==c["move"]
        actual=frames[ply+2]["move"] if len(frames)>ply+2 else "terminal"
        row=next(r for r in map(json.loads,(folder/"candidate.jsonl").read_text().splitlines()) if r["ply"]==ply)
        assert row["digest"]==c["privateDigest"]
        exact=[]
        for i,fen in enumerate(row["roots"]):
            pieces=FowBoard(fen).piece_map()
            if ''.join(pieces[k].symbol() if k in pieces else '-' for k in range(64))==frames[ply]["board"]:
                exact.append(i)
        # Equal credit per quarter, then equal credit per original decision.
        narrow=[measure(f,actual) for f in c["narrow"]]
        small={k:mean(f[k] for f in narrow) for k in narrow[0]}
        small["placement"]=sum(bool(set(exact)&set(c["order"][i:i+32])) for i in range(0,128,32))/4
        wide=dict(measure(c["wide"],actual),placement=float(bool(exact)))
        rows.append(dict(seed=c["seed"],folder=c["folder"],ply=ply,actual=actual,at32=small,at128=wide,belief=c["belief"]))
    if not rows:
        save(out/"review.json",dict(decisions=0,cohort=sealed["cohort"],forecastHash=sha(file)))
        return
    results={arm:{k:mean(r[arm][k] for r in rows) for k in rows[0][arm]} for arm in ("at32","at128")}
    ks=tuple(rows[0]["at32"])
    byseed=defaultdict(list)
    for r in rows:byseed[r["seed"]].append([r["at128"][k]-r["at32"][k] for k in ks])
    units=list(byseed.values());rng=np.random.default_rng(128608)
    ids=rng.integers(len(units),size=(10000,len(units)))
    numer=np.array([np.sum(v,axis=0) for v in units])[ids].sum(axis=1)
    denom=np.array([len(v) for v in units])[ids].sum(axis=1)
    ci=np.quantile(numer/denom[:,None],[.025,.975],axis=0)
    save(out/"review.json",dict(cohort=sealed["cohort"],decisions=len(rows),seedFamilies=len(units),summary=results,
         wideMinusNarrow95={k:v.tolist() for k,v in zip(ks,ci.T)},medianAvailableBoards=median(r["belief"] for r in rows),
         medianFullProbeSeconds=median(c["seconds"] for c in sealed["cases"]),rows=rows,forecastHash=sha(file)))


if __name__=="__main__":
    with compute_slot("audit 128-world and 32-world first-reply coverage on the same turns"):
        cfg=read(DESIGN)
        dest=ROOT/"results"/cfg["id"];dest.mkdir(exist_ok=False)
        save(dest/"protocol.json",cfg);seal(dest,cfg);score(dest)


"""Learn which represented opponent piece will move, preserving each piece's reply policy."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
import chess
import numpy as np
from referee import FowBoard, fow_moves, observation
from uniform_random import ObservationTracker
from benchmarks.compute_slot import compute_slot
from benchmarks.exchange_choice import reply_support as replies
from benchmarks.submission_composition.study import read, save, sha


def tags(group, own, white, ply, attacks):
    role, square = group.split("/")
    sq = chess.parse_square(square)
    def category(ch):
        if ch in "?-":
            return ch
        if ch.isupper() == white:
            return "own"
        return "same" if ch.lower() == role else "other"
    last, age = "?", "never"
    for i, view in enumerate(reversed(own)):
        if view[sq] != "?":
            last = category(view[sq])
            age = "now" if not i else "1-2" if i<=2 else "3-8" if i<=8 else "9-16" if i<=16 else "older"
            break
    relative = sq if white else sq^56
    return [f"role/{role}", f"current/{category(own[-1][sq])}", f"last/{last}", f"age/{age}",
            f"role-last-age/{role}/{last}/{age}", f"rank/{relative//8}", f"file/{relative%8}",
            f"phase/{ply//16}", f"canCaptureMover/{int(attacks)}"]


def private_case(row, own, white):
    ply = row["ply"]
    action = chess.Move.from_uci(row["move"])
    by_group = defaultdict(Counter)
    uniform = Counter()
    attacking = set()
    cache = {}
    end = 0
    for fen, copies in Counter(row["roots"]).items():
        b = FowBoard(fen)
        assert b.turn==white and observation(b,white)==own[-1] and action in fow_moves(b)
        defender = not white
        prior = observation(b,defender)
        rights = int(b.castling_rights & b.occupied_co[defender])
        b.push(action)
        menu = fow_moves(b)
        if b.is_attacked_by(defender,b.king(white)) or b.halfmove_clock>=100 or not menu:
            end += copies
            continue
        view = observation(b,defender)
        key = prior,view,rights
        if key not in cache:
            t = ObservationTracker(defender,rights=rights)
            t.observe(prior)
            t.observe(view)
            cache[key] = replies.distribution(t,ply+1)
        policy = cache[key]
        assert set(policy)=={m.uci() for m in menu}
        for m in menu:
            u = m.uci()
            group = view[m.from_square].lower()+"/"+u[:2]
            by_group[group][u] += copies*policy[u]
            uniform[u] += copies/len(menu)
            if (m.to_square==action.to_square or
                b.is_en_passant(m) and m.to_square+(-8 if defender else 8)==action.to_square):
                attacking.add(group)
    total = len(row["roots"])
    live = total-end
    groups = sorted(by_group)
    distribution = [{u:v/sum(by_group[g].values()) for u,v in by_group[g].items()} for g in groups]
    mass = [sum(by_group[g].values())/live for g in groups]
    assert not live or abs(sum(mass)-1)<1e-8
    baseline = {u:v/total for u,v in uniform.items()}
    baseline[replies.END] = end/total
    return dict(groups=groups, tagRows=[tags(g,own,white,ply,g in attacking) for g in groups],
                mass=mass,conditional=distribution,uniformLegal=baseline,endMass=end/total,roots=total)


def prepare(task):
    game, views, train, study = task
    spec = read(game/"spec.json")
    assert spec["stage"]=="population" and spec["opponent"]=="frozen"
    rows = list(map(json.loads,(game/"candidate.jsonl").read_text().splitlines()))
    phases = [(s,s+7) for s in range(16,96,8)] if train else [(16,39),(40,63),(64,95)]
    panel=[]
    for lo,hi in phases:
        turns=[r for r in rows if lo<=r["ply"]<=hi]
        meta=dict(game=str(game.relative_to(ROOT)),seed=spec["seed"],phase=lo,cohort=game.parents[2].name)
        if not turns:
            panel.append(dict(**meta,status="no turn"))
            continue
        def rank(r):
            return sha256(f"{study}/{game.parent.name}/{r['ply']}".encode()).digest()
        row=min(turns,key=rank)
        if row["source"]!="search" or row["error"] or not row["roots"]:
            panel.append(dict(**meta,status="unavailable",ply=row["ply"]))
            continue
        feat=private_case(row,views[:row["ply"]+1],spec["color"]=="white")
        panel.append(dict(**meta,**feat,status="sealed",ply=row["ply"],move=row["move"]))
    return panel


def labels(rows):
    data={}
    for game in sorted({r["game"] for r in rows}):
        frames=read(ROOT/game/"replay.json")["frames"]
        side="black" if read(ROOT/game/"spec.json")["color"]=="white" else "white"
        for r in rows:
            if r["game"]!=game or r["status"]!="sealed":
                continue
            i=r["ply"]
            assert r["move"]==frames[i+1]["move"]
            reply=frames[i+2]["move"] if i+2<len(frames) else replies.END
            group=replies.END
            if reply!=replies.END:
                role=frames[i+1][side][chess.parse_square(reply[:2])]
                assert role.lower() in "pnbrqk" and role.isupper()==(side=="white")
                group=role.lower()+"/"+reply[:2]
            data[game,i]=(reply,group)
    return data


def fit(rows):
    observed=labels(rows)
    eligible=[r for r in rows if r["status"]=="sealed" and observed[r["game"],r["ply"]][1] in r["groups"]]
    vocab=sorted({s for r in eligible for words in r["tagRows"] for s in words})
    lookup={tag:i for i,tag in enumerate(vocab)}
    ids=np.array([[lookup[t] for t in words] for r in eligible for words in r["tagRows"]])
    logits=np.log(np.concatenate([r["mass"] for r in eligible]))
    lengths=np.array([len(r["groups"]) for r in eligible])
    starts=np.r_[0,lengths.cumsum()[:-1]]
    true=starts+np.array([r["groups"].index(observed[r["game"],r["ply"]][1]) for r in eligible])
    weights=np.zeros(len(vocab))
    for _ in range(100):
        scores=logits+weights[ids].sum(1)
        ex=np.exp(scores-np.repeat(np.maximum.reduceat(scores,starts),lengths))
        residual=ex/np.repeat(np.add.reduceat(ex,starts),lengths)
        residual[true]-=1
        grad=np.bincount(ids.ravel(),weights=np.repeat(residual,ids.shape[1]),minlength=len(vocab))/len(eligible)
        weights-=grad+.05*weights
    return dict(weights=dict(zip(vocab,weights.tolist(),strict=True)),fitted=len(eligible),
                status=dict(Counter(r["status"] for r in rows)),labeled=len(observed),
                terminal=sum(m==replies.END for m,_ in observed.values()),
                missingTarget=sum(r["status"]=="sealed" and observed[r["game"],r["ply"]][1]!=replies.END and
                                  observed[r["game"],r["ply"]][1] not in r["groups"] for r in rows))


def decide(r, model):
    if r["status"]!="sealed":
        return r
    baseline=np.array(r["mass"])
    revised=baseline
    if len(baseline):
        log=np.log(baseline)+np.array([sum(model["weights"].get(t,0) for t in words) for words in r["tagRows"]])
        w=np.exp(log-log.max())
        revised=.5*(baseline+w/w.sum())
        assert min(revised/baseline)>=.5-1e-12
    forecasts={}
    for arm,mass in (("frozen",baseline),("learned",revised)):
        m=Counter({replies.END:r["endMass"]})
        g={replies.END:r["endMass"]}
        for group,q,d in zip(r["groups"],mass,r["conditional"],strict=True):
            g[group]=(1-r["endMass"])*float(q)
            m.update({u:g[group]*v for u,v in d.items()})
        assert abs(sum(m.values())-1)<1e-8 and abs(sum(g.values())-1)<1e-8
        forecasts[arm]=dict(move=dict(m),group=g)
    return {**{k:r[k] for k in ("game","seed","phase","cohort","status","ply","move","roots","uniformLegal")},
            "groupCount":len(baseline),"forecasts":forecasts}


def grade(rows,seed):
    truth=labels(rows)
    cases=[]
    for r in rows:
        if r["status"]!="sealed":
            continue
        move,group=truth[r["game"],r["ply"]]
        scores={arm:[replies.measures(d["move"],move)["brier"],replies.measures(d["group"],group)["brier"]]
                for arm,d in r["forecasts"].items()}
        base=r["forecasts"]["frozen"]
        cases.append(dict(game=r["game"],seed=r["seed"],ply=r["ply"],cohort=r["cohort"],label=move,group=group,
                          groupCount=r["groupCount"],groupMissing=group not in base["group"],moveMissing=move not in base["move"],
                          scores=scores,uniformLegal=replies.measures(r["uniformLegal"],move)["brier"]))
    panel=[c for c in cases if c["label"]!=replies.END and c["groupCount"]>=2]
    groups=defaultdict(list);cohorts=defaultdict(list)
    for c in panel:
        difference=np.subtract(c["scores"]["frozen"],c["scores"]["learned"])
        groups[c["seed"]].append(difference)
        cohorts[c["cohort"]].append(difference)
    sizes=np.array(list(map(len,groups.values())))
    sums=np.array([np.sum(v,axis=0) for v in groups.values()])
    indices=np.random.default_rng(seed).integers(len(sizes),size=(20000,len(sizes)))
    boot=sums[indices].sum(1)/sizes[indices].sum(1)[:,None]
    intervals=np.quantile(boot,[.025,.975],axis=0).T.tolist()
    cells={k:np.mean(v,axis=0).tolist() for k,v in cohorts.items()}
    return dict(status=dict(Counter(r["status"] for r in rows)),primary=len(panel),families=len(groups),
                missingGroup=sum(c["groupMissing"] for c in panel),missingMove=sum(c["moveMissing"] for c in panel),
                terminal=sum(c["label"]==replies.END for c in cases),allLiveMissingGroup=sum(c["groupMissing"] for c in cases if c["label"]!=replies.END),
                allLiveMissingMove=sum(c["moveMissing"] for c in cases if c["label"]!=replies.END),
                brierMeans={k:np.mean([c["scores"][k] for c in panel],axis=0).tolist() for k in ("frozen","learned")},
                uniformLegalBrier=np.mean([c["uniformLegal"] for c in panel]),meanGain=(sums.sum(0)/sizes.sum()).tolist(),
                paired95=intervals,byCohort=cells,
                passed=len(groups)>=24 and all(v[0]>0 for v in intervals) and len(cells)==3 and all(v[0]>=0 for v in cells.values()),
                cases=cases)


def run(plan):
    d=read(ROOT/plan["design"])
    out=ROOT/plan["output"]
    save(out/"protocol.json",plan)
    pins={**plan["hashes"],**plan["remoteHashes"]}
    assert all(sha(ROOT/path)==digest for path,digest in pins.items())
    train_games=sorted((ROOT/d["train"]).glob("population-*/game"))
    test_games=[g for s in d["transfer"] for g in sorted((ROOT/s).glob("*population-frozen*/game"))]
    assert len(train_games)==100 and len(test_games)==72
    def opening(g):
        return tuple(f["move"] for f in read(g/"replay.json")["frames"][1:17])
    familiar={opening(g) for g in train_games}
    excluded={read(g/"spec.json")["seed"] for g in test_games if opening(g) in familiar}
    train_seeds={read(g/"spec.json")["seed"] for g in train_games}
    assert not train_seeds.intersection(read(g/"spec.json")["seed"] for g in test_games)
    test_games=[g for g in test_games if read(g/"spec.json")["seed"] not in excluded]
    if os.uname().nodename == "sketch5.csail.mit.edu":
        from benchmarks.continuation_value.study_v3 import hardware
        machines=hardware(plan)
        cpus={cpu for lane in machines["lanes"] for cpu in (lane[0],lane[2])}
        os.sched_setaffinity(0,cpus)
        save(out/"placement.json",machines)
    workers=min(plan["workers"],len(os.sched_getaffinity(0)) if hasattr(os,"sched_getaffinity") else os.cpu_count() or 1)
    save(out/"resources.json",dict(workers=workers,cpuAffinity=sorted(os.sched_getaffinity(0)) if hasattr(os,"sched_getaffinity") else None,
                                   blasThreads=os.environ.get("OPENBLAS_NUM_THREADS"),gpu=0))
    with ProcessPoolExecutor(workers,initializer=replies.start,initargs=(d["replyModel"],)) as pool:
        def private_inputs(games,train):
            for g in games:
                side=read(g/"spec.json")["color"]
                views=[f[side] for f in read(g/"replay.json")["frames"]]
                yield g,views,train,d["id"]
        training=[r for panel in pool.map(prepare,private_inputs(train_games,True)) for r in panel]
        model=fit(training)
        save(out/"model.json",model)
        forecasts=[decide(r,model) for panel in pool.map(prepare,private_inputs(test_games,False)) for r in panel]
    save(out/"forecasts.json",forecasts)
    report=grade(read(out/"forecasts.json"),d["seed"])
    assert all(sha(ROOT/path)==digest for path,digest in pins.items())
    report.update(excludedSeedFamilies=sorted(excluded),trainingGames=len(train_games),transferGames=len(test_games),
                  modelSha256=sha(out/"model.json"),forecastsSha256=sha(out/"forecasts.json"),pins=len(pins))
    save(out/"review.json",report)
    print(json.dumps({k:v for k,v in report.items() if k!="cases"}))


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("--plan",type=Path,required=True)
    with compute_slot("fit and test the private opponent move-origin model"):
        run(read(ap.parse_args().plan))

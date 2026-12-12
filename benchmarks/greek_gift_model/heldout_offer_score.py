"""Score the opponent-action likelihood on separate, outcome-blind opening families."""
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from math import exp,isfinite,log
from pathlib import Path
import random
from statistics import mean, median
import time
from types import SimpleNamespace

from benchmarks.greek_gift_model.escape_continuations import prepare_engine, base
from benchmarks.greek_gift_model.heldout_offer_cases import DESIGN, OUT, ROOT, read, save
from benchmarks.v5_deadline_reserve.player import Worker, wire
from referee import FowBoard, fow_moves


def run_policy(binary, side, turns, seed):
    actor = Worker(SimpleNamespace(brain=str(binary),engine=str(base.ENGINE),seed=seed,rounds=64),"candidate",side[0])
    previous, rows = "-", []
    try:
        for i,turn in enumerate(turns,1):
            bank = turn["clock"]
            end = time.monotonic() + bank - min(2.,bank*.25)
            actor.send(wire(i,previous,"-",bank,end,turn["views"]))
            row = actor.read(end+2)
            assert row and row["seq"] == i and (row["choice"]=="-" or row["choice"] in turn["legal"])
            policy = row.get("strategy")
            missing = not policy
            uniform = 1/len(turn["legal"])
            if missing:
                probability = uniform
            else:
                assert set(policy)<=set(turn["legal"]) and all(isfinite(x) and 0<=x<=1 for x in policy.values())
                assert abs(sum(policy.values())-1)<.001
                probability = .8*policy.get(turn["action"],0.) + .2*uniform
            rows.append(dict(mixed=probability,uniform=uniform,missing=missing,move=turn["action"],
                             positions=row.get("positions"), recommendation=row["choice"]))
            previous = turn["action"]
    finally:
        actor.close()
    return rows


def unsafe(fen, action):
    board = FowBoard(fen)
    actor = board.turn
    move = board.parse_uci(action)
    assert move in fow_moves(board) and board.is_capture(move)
    board.push(move)
    return board.is_attacked_by(not actor, board.king(actor))


def aggregate(case, cache, keys, seed):
    by_diagram = Counter(r["placement"] for r in case["histories"])
    logs, risks, missing = defaultdict(list), [], 0
    for key, hist in zip(keys,case["histories"],strict=True):
        rows = cache[key, seed]
        prior = -log(len(by_diagram)*by_diagram[hist["placement"]])
        for name, addition in (("uniform",0.),("menu",log(rows[-1]["uniform"])),("offer",log(rows[-1]["mixed"])),
                               ("all",sum(log(r["mixed"]) for r in rows))):
            logs[name].append(prior+addition)
        risks.append([int(unsafe(hist["fen"],m)) for m in case["offered"]])
        missing += int(rows[-1]["missing"])
    models={}
    for name, likelihoods in logs.items():
        weight = [exp(x-max(likelihoods)) for x in likelihoods]
        z=sum(weight)
        dist=defaultdict(float)
        for h,w in zip(case["histories"],weight,strict=True):
            dist[h["placement"]] += w/z
        assert abs(sum(dist.values())-1)<1e-8
        models[name]=dict(placement=dict(dist),risk=[sum(w*x[j] for w,x in zip(weight,risks,strict=True))/z
                                                     for j in range(len(case["offered"]))])
    return dict(seed=seed, missing=missing, histories=len(keys), models=models)


def labels(case, predictions):
    file=ROOT/case["file"]
    assert base.hash_file(file)==case["sha"]
    board=FowBoard()
    for f in read(file)["frames"][1:case["ply"]+1]:
        board.push_uci(f["move"])
    fen = board.fen(en_passant="fen",promoted=True)
    assert fen in {h["fen"] for h in case["histories"]}
    placement = board.board_fen()
    losses=[int(unsafe(fen,action)) for action in case["offered"]]
    models={}
    for name in predictions[0]["models"]:
        entries=[p["models"][name] for p in predictions]
        masses=[e["placement"][placement] for e in entries]
        models[name] = dict(mass=mean(masses),logMass=mean(map(log,masses)),
                            modalHit=mean(placement==min(e["placement"], key=lambda k:(-e["placement"][k],k)) for e in entries),
                            brier=mean(mean((est-y)**2 for est,y in zip(e["risk"],losses,strict=True)) for e in entries))
    return dict(id=case["id"],panel=case["panel"],color=case["side"],ply=case["ply"],opponent=case["team"],
                histories=len(case["histories"]),placements=len(entries[0]["placement"]),offered=case["offered"],
                actual=placement,losses=losses,models=models,missing=sum(p["missing"] for p in predictions),
                total=sum(p["histories"] for p in predictions))


def summary(rows):
    panels={}
    rng=random.Random(2675631007)
    strata=defaultdict(list)
    for panel in ("Greek Gift","Other teams"):
        selected=[r for r in rows if r["panel"]==panel]
        if not selected:
            panels[panel]=dict(games=0)
            continue
        comparisons={}
        for name in ("menu","uniform"):
            comparisons[name] = mean(r["models"]["offer"]["logMass"]-r["models"][name]["logMass"] for r in selected)
        measures={k:dict(medianTrueMass=median(r["models"][k]["mass"] for r in selected),
                         modalHit=mean(r["models"][k]["modalHit"] for r in selected),
                         brier=mean(r["models"][k]["brier"] for r in selected),
                         logGainAgainstUniform=mean(r["models"][k]["logMass"]-r["models"]["uniform"]["logMass"]
                                                    for r in selected)) for k in ("offer","uniform","menu","all")}
        for r in selected:
            strata[panel,r["color"]].append(r["models"]["offer"]["logMass"]-r["models"]["uniform"]["logMass"])
        panels[panel]=dict(games=len(selected),observerColors=dict(Counter(r["color"] for r in selected)),
                           teams=sorted({r["opponent"] for r in selected}),gains=comparisons,models=measures,
                           coverage=1-sum(r["missing"] for r in selected)/sum(r["total"] for r in selected),
                           losses=sum(sum(r["losses"]) for r in selected),offeredMoves=sum(len(r["losses"]) for r in selected))
    draws=sorted(mean(x for v in strata.values() for x in rng.choices(v,k=len(v))) for _ in range(4000)) if rows else []
    interval=[draws[99],draws[3899]] if draws else []
    passed=bool(interval and interval[0]>0 and all(p["games"]>=12 and len(p["observerColors"])==2 and
                min(p["gains"].values())>=.10 and p["coverage"]>=.9 and
                p["models"]["offer"]["brier"]<=p["models"]["uniform"]["brier"]+.01 for p in panels.values()))
    return dict(panels=panels,paired95=interval,advance=passed)


def main():
    cases=read(OUT/"cases.json")["cases"]
    sealed=OUT/"predictions.json"
    assert not sealed.exists() and not (OUT/"result.json").exists()
    binary, pins=prepare_engine()
    requests={}
    grouping={}
    for c in cases:
        keys=[]
        side="white" if c["side"]=="black" else "black"
        for hist in c["histories"]:
            key=sha256(json.dumps([side,hist["turns"]],sort_keys=True).encode()).hexdigest()
            requests[key]=(side,hist["turns"])
            keys.append(key)
        grouping[c["id"]]=keys
    seeds=(2675620001,2675620101)
    dest=OUT/"policies"
    dest.mkdir(exist_ok=False)
    def work(query):
        key,seed=query
        side,turns=requests[key]
        rows=run_policy(binary,side,turns,seed)
        save(dest/f"{key}-{seed}.json",rows)
        return query,rows
    with ThreadPoolExecutor(max_workers=3) as pool:
        cache=dict(pool.map(work,[(k,s) for k in requests for s in seeds]))
    predictions={c["id"]:[aggregate(c,cache,grouping[c["id"]],s) for s in seeds] for c in cases}
    save(sealed,dict(cases=base.hash_file(OUT/"cases.json"), protocol=base.hash_file(DESIGN),
                     code=base.hash_file(Path(__file__)),release=pins,policies=len(cache),predictions=predictions))
    # First access to actual opponent moves and placement occurs after predictions are sealed.
    rows=[labels(c,predictions[c["id"]]) for c in cases]
    result=summary(rows)
    save(OUT/"result.json",dict(**result, predictions=base.hash_file(sealed), rows=rows))
    print(json.dumps(result,indent=2),flush=True)


if __name__=="__main__":
    with base.compute_slot("Check opponent action forecasts against previously unseen opening diagrams"):
        main()

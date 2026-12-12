"""Independently replicate exact-reply calibration and shadow a deadline-driven player."""
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import argparse
import hashlib
import json
import os
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import numpy as np
from benchmarks.compute_slot import compute_slot
from benchmarks.continuation_value.study_v3 import hardware
from benchmarks.exchange_choice import tactical_menu_study as study, followup_rollout as rollout
from benchmarks.exchange_choice.exact_reply_player import choose,challenger
from benchmarks.submission_composition.study import read,save,sha

ID="sketch5-exact-defensive-replies-2026-11-18-v1"
COLLECTIONS=["sketch5-king-support-games-2026-11-17-rc1-package2","sketch5-king-posterior-games-2026-11-17-rc1",
             "sketch5-fast-material-games-2026-11-18-v1","sketch5-sighting-recovery-player-2026-11-17-rc1"]


def register():
    prior=read(ROOT/f"benchmarks/plans/{study.ID}.json")
    review=ROOT/"results"/(study.ID.replace("sketch5-","local-")+"-review.json")
    r=read(review)
    assert not r["fittedEarnedDecisionTest"] and r["contrasts"]["fittedOverbase"]["interval"][0]>0
    assert min(r["contrasts"]["fittedOverbase"]["opponents"].values())>0
    seen=set()
    for sides in prior["training"]:
        x=[read(ROOT/f)["ownMoves"] for f in sides]
        seen.add(tuple(x[i%2][str(i)] for i in range(12) if str(i) in x[i%2]))
    burnt=set()
    for spec in prior["test"]:
        seen.add(tuple(f["move"] for f in read(ROOT/spec["replay"])["frames"][1:13]))
        burnt.add(spec["seed"])
    for spec in read(ROOT/"results/sketch5-private-followup-rollout-2026-11-18-v1/protocol.json")["cases"]:
        burnt.add(spec["seed"])
    inputs={}
    model=study.pin(ROOT/"results"/study.ID/"model.json",inputs)
    grouped={}
    for source in COLLECTIONS:
        pairs=defaultdict(list)
        for path in sorted((ROOT/"results"/source).glob("*/*population-*/game/spec.json")):
            spec=read(path);game=path.parent
            if spec.get("stage")!="population":continue
            launch=game/"candidate.launch.json"
            if not launch.exists():continue
            if read(launch).get("candidate")=="Fogitos v5 — combined correctness repair":
                actor="candidate"; op=spec["opponent"]
            elif spec["opponent"]=="frozen" and source==COLLECTIONS[2]:
                actor="opponent";op="memory-growth"
            elif spec["opponent"]=="misty-resolve" and source==COLLECTIONS[3]:
                actor="candidate";op="misty-resolve"
            else:continue
            opening=tuple(f["move"] for f in read(game/"replay.json")["frames"][1:13])
            pairs[op,spec["seed"]].append((game,spec,actor,opening))
        for (op,seed), games in pairs.items():
            if seed in burnt or len(games)!=2 or any(o in seen or len(o)!=12 for _,_,_,o in games):continue
            if seed in grouped:continue
            rows=[]
            for game,s,actor,o in games:
                side=s["color"] if actor=="candidate" else ("black" if s["color"]=="white" else "white")
                rows.append(dict(game=str(game.relative_to(ROOT)),seed=seed,opponent=op,side=side,
                                 frozenActor=source!=COLLECTIONS[3],cohort=source,
                                 trace=study.pin(game/(actor+".jsonl"),inputs), replay=study.pin(game/"replay.json",inputs)))
            grouped[seed]=rows
    games=[g for rows in grouped.values() for g in rows]
    assert len(grouped)>=24 and len({g["opponent"] for g in games})>=3
    sources=dict(prior["hashes"])
    for fname in ("exact_reply_player","exact_reply_study","grade_tactical_menus"):
        f=ROOT/f"benchmarks/exchange_choice/{fname}.py"
        sources[str(f.relative_to(ROOT))]=sha(f)
    plan=dict(id=ID,output="results/"+ID,model=study.MODEL,correction=model,
              workers=32,resources=dict(maximumWorkers=16),test=games,seed=196003977,seconds=.4,hashes=sources,remoteHashes=inputs,
              protocol=[
              "Separate hypothesis from the failed four-slot combined selector. Hold the previous model and coefficients fixed. Predict by integrating every legal opposing reply. No tactical-group sampling or retuning. Replicate multiclass Brier improvement on new archive seeds with 12-ply opening exclusion against all teacher/development inputs and previously tested transfer seeds. Both colors per family. Include missing/terminal labels. Family bootstrap 20000 draws, at least 24 families, require lower 95% bound >0, no negative opponent cell with >=12 scoreable turns; disclose smaller cells.",
              "Select one reached turn by fixed hash in each of plies 16–39, 40–63, 64–95 before seeing outcomes or whether a search occurred. For a frozen-v5 actor, use its own native move and its best-ranked distinct alternative within 0.20 of the best value, fully represented in the same guard, with no extra sampled king risk. No material prefilter. Other focal actors contribute only to forecast replication.",
              "Separately run frozen versus calibrated exhaustive-reply controllers on the same up-to-32 native boards, shuffled once per turn. Each scores both first moves via the mean of both players’ private value estimates after a reply, exact terminal points, starting board weights unchanged. Within 400ms save complete paired root prefixes after at least eight occurrences (or every available board when fewer). Keep native unless expected gain >0.03. No learning, referee truth or opponent move supplied. Alternate arm order by hash. Each has its full clock and cold policy caches. Also measure both scores with all roots outside clock, clearly diagnostic. At least four distinct frozen actor seed families must change the chosen move relative to uncorrected at identical fully integrated roots and at matched live wall time on the same position, in the same direction. At least 90% timely legal candidate publications among eligible two-action comparisons, zero >450ms overruns. If forecast replication and operational gate both pass, earn a separately registered playing trial. No game points from shadow decisions."
              ])
    save(ROOT/f"benchmarks/plans/{ID}.json",plan)
    print(len(games),len(grouped),Counter(g["opponent"] for g in games))


def evaluate(task):
    spec,seed,seconds=task
    rows=list(map(json.loads,(ROOT/spec["trace"]).read_text().splitlines()))
    results=[]
    for lo,hi in ((16,39),(40,63),(64,95)):
        meta=dict(game=spec["game"],seed=spec["seed"],opponent=spec["opponent"],phase=lo)
        turns=[r for r in rows if lo<=r["ply"]<=hi]
        if not turns:
            results.append(dict(**meta,status="no turn"))
            continue
        def rank(r):
            return hashlib.sha256(f"{ID}/{spec['game']}/{r['ply']}".encode()).digest()
        row=min(turns,key=rank)
        if row.get("source")!="search" or row.get("error") or not row.get("roots"):
            results.append(dict(**meta,status="unavailable",ply=row["ply"]))
            continue
        draw=seed^int.from_bytes(rank(row)[:8],"big")
        forecasts=study.forecasts(row,draw,study.COEF,32,4)
        alt=challenger(row) if spec["frozenActor"] else None
        shadow=None
        if alt:
            rng=np.random.default_rng(draw)
            roots=[row["roots"][i] for i in rng.choice(len(row["roots"]),min(32,len(row["roots"])),replace=False)]
            actions=[row["move"],alt]
            shadow={"actions":actions}
            for arm in (("base","fitted") if draw%2 else ("fitted","base")):
                coef=study.COEF if arm=="fitted" else None
                shadow[arm]=choose(roots,actions,row["ply"],rollout.PLAYER,coef,seconds)
            for arm in ("base","fitted"):
                if shadow[arm]["done"]==len(roots):
                    shadow[arm+"All"]=shadow[arm]
                else:
                    shadow[arm+"All"]=choose(roots,actions,row["ply"],rollout.PLAYER,study.COEF if arm=="fitted" else None,30.)
                assert shadow[arm+"All"]["done"]==len(roots)
        results.append(dict(**meta,status="sealed",ply=row["ply"],move=row["move"],shadow=shadow,
                            forecasts={a:forecasts["forecasts"][a] for a in ("base","fitted")}))
    return results


def run(plan):
    dest=ROOT/plan["output"];dest.mkdir(exist_ok=False)
    pins={**plan["hashes"],**plan["remoteHashes"]}
    assert all(sha(ROOT/k)==v for k,v in pins.items())
    place=hardware(plan)
    cpus={c for lane in place["lanes"] for c in (lane[0],lane[2])}
    os.sched_setaffinity(0,cpus)
    workers=min(len(cpus),plan["workers"])
    save(dest/"resources.json",dict(workers=workers,placement=place))
    save(dest/"protocol.json",plan)
    coef=read(ROOT/plan["correction"])["coefficients"]
    with ProcessPoolExecutor(workers,initializer=study.init_fit,initargs=(plan["model"],coef)) as pool:
        rows=[r for game in pool.map(evaluate,((s,plan["seed"],plan["seconds"]) for s in plan["test"])) for r in game]
    save(dest/"forecasts.json",rows)
    assert all(sha(ROOT/k)==v for k,v in pins.items())
    save(dest/"receipt.json",dict(protocol=sha(dest/"protocol.json"),sealed=sha(dest/"forecasts.json"),pins=len(pins)))


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("stage",choices=("register","run"))
    if ap.parse_args().stage=="register":register()
    else:
        with compute_slot("exact opposing-reply replication and timed shadow decisions"):run(read(ROOT/f"benchmarks/plans/{ID}.json"))

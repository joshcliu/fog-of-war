"""Offer a second, search-trained reply using four simulated opponent-private views."""
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import islice
import json
from pathlib import Path
from statistics import mean, median
import sys
from time import perf_counter

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
import chess
import numpy as np
import torch
from referee import fow_moves, observation, outcome, position_key
from benchmarks.compute_slot import compute_slot
from benchmarks.correction_returns.branch import position
from benchmarks.strategic_options.register_follow_through import PLAN
from benchmarks.strategic_options.survey import model_paths
from benchmarks.strategic_options.verify import reply_edges
from benchmarks.submission_composition.study import read,save,sha
from research.joint_history_player import PrivateHistory
from research.search_apprentice import Apprentice

DESIGN = Path(__file__).resolve().with_name("private-reply-beam.json")
DESCRIBE = ROOT/"results/local-defender-policy-queries-2026-11-17-v1/queries.json"
LINUX = ROOT/"results/sketch5-defender-policy-queries-2026-11-17-v1"
FAMILY = ROOT/"results/local-population-rollout-policies-2026-11-16-v1/families.json"
PARENT = ROOT/"results/local-private-search-apprentice-data-2026-11-16-v1/sources.json"


@torch.inference_mode()
def shortlist(model, white, views, own_move, menu, prior):
    """Only the simulated defender's observations, own move and menu enter the network."""
    assert len(views)==4 and 0 < len(prior) <= len(menu)
    memory=PrivateHistory(white)
    for i,v in enumerate(views):
        memory.observe(v)
        if i==1:
            memory.record_move(chess.Move.from_uci(own_move))
    moves=list(map(chess.Move.from_uci,menu))
    data=memory.encode(moves)
    logits,risk,_=model(*(torch.from_numpy(a)[None] for a in data))
    scores=model.played(logits,risk,torch.ones_like(risk,dtype=torch.bool))[0].tolist()
    assert len(scores)==len(menu) and all(np.isfinite(scores))
    order=sorted(prior,key=lambda m:(-prior[m],m))
    by_model=sorted(zip(menu,scores),key=lambda pair:(-pair[1],pair[0]))
    other=next((m for m,_ in by_model if m!=order[0] and m in prior),None)
    return dict(control=order[:2],learned=[order[0]]+([other] if other else []))


def archive_positions(design, exclusions, seals):
    used_seeds,used_openings=exclusions
    counts=Counter()
    odds,head=map(read,model_paths())
    for name in design["transfer"]:
        path=ROOT/"benchmarks/plans"/(name+".json")
        seals[str(path.relative_to(ROOT))]=sha(path)
        p=read(path)
        for c in p["cases"].values():
            opening=sha256(c["opening"].encode()).hexdigest()
            if c["originSeed"] in used_seeds or opening in used_openings:
                counts["excludedOrigins"]+=1
                continue
            used_seeds.add(c["originSeed"])
            used_openings.add(opening)
            b0,reps,_,private=position(p,c)
            white=c["side"]!="white"
            seat="white" if white else "black"
            for j in p["jobs"]:
                if j["repeat"]!=0 or j["parent"]!=c["index"]:
                    continue
                d=ROOT/p["output"]/f"branch-{j['index']:04d}"
                with (d/"moves.jsonl").open() as f:
                    ev=[json.loads(x) for x in islice(f,3)]
                    reached=bool(next(f,""))
                if not reached:
                    assert read(d/"result.json")["status"]=="complete"
                    counts["endedBeforeFourthMove"]+=1
                    continue
                board=b0.copy(stack=False)
                ledger=reps.copy()
                views=[private[seat]["observations"][-1]]
                for e in ev:
                    assert e["move"] in {m.uci() for m in fow_moves(board)}
                    board.push_uci(e["move"])
                    ledger[position_key(board)]+=1
                    views.append(observation(board,white))
                assert outcome(board,ledger) is None and board.turn==white
                menu=sorted(m.uci() for m in fow_moves(board))
                prior={m.uci():v for m,v in reply_edges(board,odds,head["weights"])}
                key=str(d.relative_to(ROOT))
                for f in (d/"moves.jsonl", d/seat/"private-rpc.jsonl"):
                    seals[str(f.relative_to(ROOT))]=sha(f)
                counts["included"]+=1
                yield dict(key=key,origin=name+"/"+str(c["index"]),side=seat,opponent=j["opponent"],
                           views=views,own=ev[1]["move"],menu=menu,prior=prior,ply=c["ply"]+3)
    return counts


def fourth_play(row):
    """Recover the actual response only after forecasts are written to disk."""
    folder=ROOT/row["key"]
    messages=[]
    with (folder/row["side"]/"private-rpc.jsonl").open() as f:
        while True:
            a=json.loads(next(f))["value"]
            b=json.loads(next(f))["value"]
            if a.get("op")=="restore":
                assert a["observations"][-1]==row["views"][0]
            if a.get("op")=="observe":
                messages.append(a["observation"])
            if a.get("op")=="play" and len(messages)==1:
                assert b["move"]==row["own"]
            if a.get("op")=="play" and len(messages)==3:
                assert messages==row["views"][1:] and b["legal"]==row["menu"] and b["ply"]==row["ply"]
                with (folder/"moves.jsonl").open() as game:
                    record=json.loads(next(islice(game,3,4)))
                assert record["move"]==b["move"] and b["move"] in row["menu"]
                return b["move"]


def run():
    design=read(DESIGN)
    out=ROOT/"results"/design["id"]
    out.mkdir(exist_ok=True)
    if any(out.iterdir()):
        raise FileExistsError(f"Refusing to replace existing forecasts in {out}")
    net_path=ROOT/design["populationModel"]
    assert sha(net_path)==read(net_path.with_name("frozen.json"))["checkpoints"]["pooled"]
    torch.set_num_threads(1)
    net=Apprentice()
    net.load_state_dict(torch.load(net_path, map_location="cpu", weights_only=True))
    net.eval()
    seals={str(f.relative_to(ROOT)):sha(f) for f in (DESIGN,Path(__file__).resolve(),net_path,FAMILY,PARENT,PLAN,DESCRIBE,*model_paths())}
    sample=read(FAMILY)
    apprentice=read(PARENT)
    used_seeds={c["originSeed"] for c in read(PLAN)["cases"].values()}
    used_opens={sha256(c["opening"].encode()).hexdigest() for c in read(PLAN)["cases"].values()}
    for r in sample["train"]+sample["test"]:
        used_seeds.add(r["seed"])
        used_opens.add(r["opening"])
    for key in ("train","public","validation"):
        for r in apprentice[key]:
            used_opens.add(r["group"])
            if "spec" in r: used_seeds.add(r["spec"]["seed"])
    dev=[]
    for i,c in enumerate(read(DESCRIBE)):
        r=dict(side=c["side"],views=c["private"]["observations"][-4:],
               own=c["private"]["ownMoves"][str(c["ply"]-2)],menu=c["legal"],prior=c["behavior"])
        dev.append(dict(case=i,**shortlist(net,r["side"]=="white",r["views"],r["own"],r["menu"],r["prior"])))
    forecasts=[]
    durations=[]
    matched=archive_positions(design,(used_seeds,used_opens),seals)
    while True:
        try: r=next(matched)
        except StopIteration as e:
            counts=e.value
            break
        start=perf_counter()
        offers=shortlist(net,r["side"]=="white",r["views"],r["own"],r["menu"],r.pop("prior"))
        durations.append(perf_counter()-start)
        forecasts.append(dict(**r,**offers))
    save(out/"forecasts.json",dict(development=dev,transfer=forecasts))
    save(out/"pins.json",seals)
    save(out/"protocol.json",design)
    real=read(LINUX/"review.json")
    assert read(LINUX/"independent-review.json")["registeredGate"]
    example=[]
    devel=Counter()
    for r,c in zip(dev,real["cases"],strict=True):
        for actual,n in c["votes"].items():
            for arm in ("control","learned"):
                devel[arm]+=n*(actual in r[arm])
        if c["origin"]==9:example.append(dict(**r,votes=c["votes"]))
    bybot=defaultdict(Counter)
    byorigin=defaultdict(list)
    scored=[]
    for r in forecasts:
        actual=fourth_play(r)
        a,b=[int(actual in r[arm]) for arm in ("control","learned")]
        bybot[r["opponent"]].update(count=1,control=a,learned=b)
        byorigin[r["origin"]].append(b-a)
        scored.append(dict(key=r["key"],actual=actual))
    a=np.array([mean(x) for x in byorigin.values()])
    assert len(a)>0
    rng=np.random.default_rng(853177)
    lo,hi=np.quantile(a[rng.integers(len(a),size=(20000,len(a)))].mean(axis=1),[.025,.975])
    ms=1e3*median(durations)
    passed=len(a)>=16 and lo>0 and ms<5 and len(bybot)==2 and all((b["learned"]-b["control"])/b["count"]>=.05 for b in bybot.values())
    report=dict(origins=len(a),dispositions=counts,development=devel,example=example,transfer=bybot,originGain=float(a.mean()),
                ci=[float(lo),float(hi)],medianSinglePositionMs=ms,passed=bool(passed),predictionsHash=sha(out/"forecasts.json"))
    save(out/"observed.json",scored)
    save(out/"review.json",report)
    print(json.dumps(report))


if __name__=="__main__":
    with compute_slot("qualify the two-reply private search proposer"):
        run()

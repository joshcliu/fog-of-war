"""Measure native sampled line support and practical exposure on frozen-v5 decisions."""
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import json
import sys

import chess
import numpy as np

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from referee import FowBoard, fow_moves, observation
from benchmarks.compute_slot import compute_slot
from benchmarks.scouting_value.grade_paired_ray import independent_targets
from benchmarks.scouting_value.paired_ray_trainer import PLAN, opening, selected_cases, targets
from benchmarks.submission_composition.study import read,save,sha
from research.line_posterior import posterior_risk
from research.paired_consequences import LineModel,PrivateLines

DESIGN=Path(__file__).with_name("ray_posterior_transfer.json")


def game_inputs(design):
    twins,train,_,_=selected_cases(read(PLAN))
    exclude_open={c["opening"] for c,*_ in train} | {c["opening"] for c in twins["cases"].values()}
    exclude_seed={s["originSeed"] for _,s,*_ in train} | {c["originSeed"] for c in twins["cases"].values()}
    exclude_open.add(opening(read(ROOT/"results/local-middlegame-exchange-transfer-2026-11-16-v1/origin-020/prefix.json")))
    jobs=[]; counts=Counter()
    for name in design["studies"]:
        for spec in sorted((ROOT/"results"/name).glob("*/*/game/spec.json")):
            s=read(spec)
            if (s["stage"],s["opponent"])!=("population","frozen"):
                continue
            frames=read(spec.parent/"replay.json")["frames"]
            op=opening(frames[1:9])
            if op in exclude_open or s["seed"] in exclude_seed or len(frames)<=8:
                counts["excluded"]+=1
                continue
            assert read(spec.parent/"audit.json")["passed"]
            jobs.append((spec.parent,s,op))
    return jobs,counts


def worker(args):
    folder,s,op,state=args
    model=LineModel(state)
    frames=read(folder/"replay.json")["frames"]
    assert [r["ply"] for r in frames]==list(range(len(frames)))
    side=s["color"]!="white"
    seat="white" if side else "black"
    trace=[json.loads(line) for line in (folder/"opponent.jsonl").read_text().splitlines()]
    rows={r["ply"]:r for r in trace}
    assert len(rows)==len(trace)
    board=FowBoard()
    view_history=[]
    counts=Counter(); sums=defaultdict(lambda: np.zeros(4)); illustrations=[]
    for t,frame in enumerate(frames[:-1]):
        view_history.append(frame[seat])
        assert frame[seat]==observation(board,side)
        played=frames[t+1]["move"]
        move=board.parse_uci(played)
        if board.turn!=side or t<8:
            board.push(move)
            continue
        row=rows[t]; assert row["move"]==played
        actor=PrivateLines(view_history,side)
        roots=[FowBoard(f) for f in (row.get("roots") or [])[:32]]
        assert all(b.turn==side and observation(b,side)==actor.last for b in roots)
        complete=bool(roots and len(roots)==row["currentWorlds"] and row["enumerationComplete"] and not row["truncated"])
        bucket="withRoots" if roots else "noRoots"
        counts[bucket+"Decisions"]+=1
        menus=[set(fow_moves(b)) for b in roots]
        for action in fow_moves(board):
            candidates=actor.rays(action.uci())
            if not candidates and action!=move:
                continue
            relevant=[b for b,menu in zip(roots,menus) if action in menu]
            found=Counter(target for b in relevant for target in targets(b,action))
            n=len(relevant)
            forecasts=[]
            for ray in candidates:
                p=model.probability(ray)
                k=found[ray.target]
                prior=state["uncertainBaseRate"]
                sampled=k/n if n else prior
                blended=posterior_risk(k,n,p,complete and n==len(roots))
                forecasts.append((ray,k,sampled,p,blended,prior))
            labels=independent_targets(board,action)
            assert labels==targets(board,action) and labels.issubset(r.target for r in candidates)
            if action==move and labels:
                counts[bucket+"PlayedExposure"]+=1
                actual=chess.Move.from_uci(frames[t+2]["move"]) if t+2<len(frames) else None
                if actual and actual.to_square in labels and chess.between(actual.from_square,actual.to_square)&chess.BB_SQUARES[action.from_square]:
                    counts[bucket+"ImmediateRayCapture"]+=1
                    illustrations.append(dict(ply=t,move=played,reply=actual.uci(),source=row.get("source"),
                          target=board.piece_at(actual.to_square).symbol(),private=frame[seat],rootCount=n))
                elif actual is None and board.king(side) in labels:
                    counts[bucket+"FinalKingExposure"]+=1
            for ray,k,sampled,p,blended,prior in forecasts:
                y=int(ray.target in labels)
                if ray.certain:
                    assert y
                    counts["knownPositive"]+=1
                    continue
                error=(np.array([sampled,blended,p,prior])-y)**2
                classes=["all","supported" if n else "unsupported"]
                if n and k==0:
                    classes.append("zeroHits")
                for tag in classes:
                    counts[tag]+=1
                    counts[tag+"Positive"]+=y
                    sums[tag]+=error
        board.push(move)
    paths={str((folder/n).relative_to(ROOT)):sha(folder/n) for n in ("replay.json","opponent.jsonl","spec.json","audit.json")}
    return dict(id=s["id"],seed=s["seed"],opening=op,counts=counts,sums={k:v.tolist() for k,v in sums.items()},
                replies=illustrations,pins=paths)


def clusters(items):
    parent=list(range(len(items)))
    def find(i):
        while parent[i]!=i:
            parent[i]=parent[parent[i]]
            i=parent[i]
        return i
    seen={}
    for i,r in enumerate(items):
        for k in (("seed",r["seed"]),("opening",r["opening"])):
            j=seen.setdefault(k,i);parent[find(i)]=find(j)
    return [find(i) for i in range(len(items))]


def metrics(rows,group,seed):
    eligible=[(r,g) for r,g in zip(rows,clusters(rows)) if r["counts"].get(group)]
    if not eligible: return None
    by=defaultdict(list)
    for r,g in eligible:
        by[g].append(np.array(r["sums"][group])/r["counts"][group])
    totals=np.stack([np.sum(v,axis=0) for v in by.values()])
    sizes=np.array([len(v) for v in by.values()])
    boot=np.random.default_rng(seed).integers(len(sizes),size=(10000,len(sizes)))
    draw=totals[boot].sum(axis=1)/sizes[boot].sum(axis=1)[:,None]
    return dict(games=len(eligible),families=len(sizes),forecasts=sum(r["counts"][group] for r,_ in eligible),
                brier=(totals.sum(axis=0)/sizes.sum()).tolist(),
                reductionCI=np.quantile(draw[:,0]-draw[:,1],[.025,.975]).tolist())


def main():
    d=read(DESIGN); out=ROOT/"results"/d["id"];out.mkdir(exist_ok=False);save(out/"protocol.json",d)
    weights=ROOT/d["model"]/"model.json"
    assert sha(weights)==d["weights"]
    jobs,exclusions=game_inputs(d);assert jobs
    state=read(weights)["line"]
    with ProcessPoolExecutor(4) as pool:
        rows=list(pool.map(worker,[(*j,state) for j in jobs]))
    save(out/"per-game.json",rows)
    total=Counter()
    for row in rows:total.update(row["counts"])
    by={k:metrics(rows,k,d["seed"]) for k in ("all","supported","unsupported","zeroHits")}
    passed=(by["all"]["families"]>=12 and by["all"]["reductionCI"][0]>0 and
            by["supported"]["brier"][0]>by["supported"]["brier"][1])
    result=dict(games=len(jobs),exclusions=exclusions,counts=total,metrics=by,qualified=passed,
                examples=[dict(game=r["id"],**m) for r in rows for m in r["replies"]],gamePin=sha(out/"per-game.json"),
                code={str(p.relative_to(ROOT)):sha(p) for p in (Path(__file__).resolve(),DESIGN,ROOT/"research/line_posterior.py")})
    save(out/"review.json",result)
    print(json.dumps({k:v for k,v in result.items() if k not in ("examples","code")}))


if __name__=="__main__":
    with compute_slot("Evaluate sampled and learned ray probabilities on frozen games"):
        main()

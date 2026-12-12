"""Complete one round of regularized policy iteration with sealed, paired fork returns."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import json
import multiprocessing
import os
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import numpy as np
import torch
from referee import FowBoard, fow_moves, position_key, outcome
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha
from benchmarks.continuation_value.study_v3 import hardware
from research.selfplay.bot import load
from research.branch_iteration import play_to,private_logits,fork_returns,value,target

MODELS={}
PLAN=None


def init(plan,lanes=None,candidates=False):
    global PLAN,MODELS
    if lanes is not None:os.sched_setaffinity(0,lanes.get())
    torch.set_num_threads(1)
    PLAN=plan
    paths=dict(plan["models"])
    if candidates:
        for k in plan["repeatsCompared"]:paths["K"+str(k)]=plan["output"]+f"/policy-{k}.pt"
    MODELS={k:load(ROOT/f) for k,f in paths.items()}


def audit_suffix(board,reps,moves,expected):
    ref=board.copy(stack=False);counts=reps.copy()
    for move in moves:
        assert outcome(ref,counts) is None
        assert move in {m.uci() for m in fow_moves(ref)}
        ref.push_uci(move);counts[position_key(ref)]+=1
    assert tuple(outcome(ref,counts))==tuple(expected)


def referee_prefix(moves):
    ref=FowBoard();counts=Counter({position_key(ref):1})
    for move in moves:
        assert outcome(ref,counts) is None and move in {m.uci() for m in fow_moves(ref)}
        ref.push_uci(move);counts[position_key(ref)]+=1
    return ref,counts


def collect(spec):
    models={spec["white"]:MODELS["start"],not spec["white"]:MODELS[spec["opponent"]]}
    env,mem,views,own=play_to(models,spec["seed"],spec["ply"],PLAN["maxPlies"])
    path=ROOT/PLAN["output"]/"forks"/f"{spec['index']:04d}.json"
    board,counts=referee_prefix(env.moves)
    if env.terminal is not None:
        assert tuple(outcome(board,counts))==tuple(env.terminal)
        save(path,dict(spec=spec,status="ended-before-fork",prefix=env.moves,terminal=env.terminal))
        return "ended-before-fork",0
    side=spec["white"];assert env.side_to_move==side and len(env.moves)==spec["ply"]
    with torch.inference_mode():
        legal,logits=private_logits(models[side],views[side],side,own[side])
        assert tuple(legal)==env.events[side].moves and set(legal)=={m.uci() for m in fow_moves(board)}
        prior=logits.softmax(-1).numpy().tolist()
    repeats=[];labels=[]
    for seed in spec["branches"]:
        siblings=fork_returns(models,env,mem,seed,PLAN["maxPlies"])
        assert len(siblings)==len(legal) and [r["moves"][0] for r in siblings]==list(legal)
        for r in siblings:audit_suffix(board,counts,r["moves"],(r["result"],r["reason"]))
        labels.append([value(r["result"],side) for r in siblings]);repeats.append(siblings)
    save(path,dict(spec=spec,status="complete",prefix=env.moves,views=views[side],own=own[side],
                   legal=legal,prior=prior,returns=labels,branches=repeats))
    return "complete",len(legal)*len(repeats)


def fit(plan,records,k):
    torch.manual_seed(plan["fitSeed"])
    torch.set_num_threads(1)
    model=load(ROOT/plan["models"]["start"])
    optimizer=torch.optim.AdamW(model.parameters(),lr=plan["learningRate"],weight_decay=.0001)
    rng=np.random.default_rng(plan["fitSeed"]); losses=[]
    for _ in range(plan["epochs"]):
        order=rng.permutation(len(records))
        for offset in range(0,len(order),plan["batch"]):
            batch=order[offset:offset+plan["batch"]];loss_values=[]
            optimizer.zero_grad()
            for ix in batch:
                d=records[ix];spec=d["spec"];own={int(key):m for key,m in d["own"].items()}
                moves,logits=private_logits(model,d["views"],spec["white"],own)
                assert tuple(d["legal"])==moves
                pi=target(d["prior"],d["returns"][:k])
                loss_values.append(-(torch.as_tensor(pi,dtype=logits.dtype)*logits.log_softmax(-1)).sum())
            loss=torch.stack(loss_values).mean();loss.backward()
            assert torch.isfinite(torch.nn.utils.clip_grad_norm_(model.parameters(),1.))
            optimizer.step();losses.append(float(loss.detach()))
    out=ROOT/plan["output"];path=out/f"policy-{k}.pt"
    with path.open("xb") as f:torch.save(dict(state=model.state_dict(),memorySize=model.memory_size),f)
    assert load(path).memory_size==model.memory_size
    return dict(k=k,checkpoint=str(path.relative_to(ROOT)),sha256=sha(path),losses=losses)


def evaluate(spec):
    models={spec["white"]:MODELS[spec["candidate"]],not spec["white"]:MODELS[spec["opponent"]]}
    env,_,_,_=play_to(models,spec["seed"],None,PLAN["maxPlies"])
    board,counts=referee_prefix(env.moves)
    assert tuple(outcome(board,counts))==tuple(env.terminal)
    row=dict(spec=spec,moves=env.moves,result=env.terminal[0],reason=env.terminal[1],points=(value(env.terminal[0],spec["white"])+1)/2)
    save(ROOT/PLAN["output"]/"games"/f"{spec['index']:04d}.json",row)
    return row["spec"],row["points"]


def compare(rows):
    table={(r["candidate"],r["opponent"],r["pair"],r["white"]):y for r,y in rows}
    assert len(table)==len(rows)
    pairs=sorted({r["pair"] for r,y in rows});summary={}
    for opponent in sorted({r["opponent"] for r,y in rows}):
        scores={p:[sum(table[p,opponent,i,side] for side in (True,False))/2 for i in pairs] for p in ("start","K1","K8")}
        diffs={}
        for ctrl in ("start","K1"):
            g=np.array(scores["K8"])-scores[ctrl]
            boot=np.random.default_rng(131017).choice(g,(10000,len(g))).mean(axis=1)
            diffs[ctrl]=dict(delta=g.mean().item(),interval95=np.quantile(boot,[.025,.975]).tolist())
        summary[opponent]=dict(gamesPerPolicy=2*len(pairs),points={p:sum(g)*2 for p,g in scores.items()},K8Contrasts=diffs)
    return summary


def main(path):
    p=read(path);out=ROOT/p["output"]
    with compute_slot(p["id"]):
        out.mkdir(exist_ok=False);save(out/"protocol.json",p)
        pins={**p["hashes"],**p["remoteHashes"]}
        for name,h in pins.items():assert sha(ROOT/name)==h,name
        hw=hardware(p);save(out/"hardware.json",hw)
        ctx=multiprocessing.get_context("spawn")
        def pool(job,specs,candidates):
            lanes=ctx.Queue()
            for lane in hw["lanes"]:lanes.put(lane)
            with ProcessPoolExecutor(hw["workers"],mp_context=ctx,initializer=init,initargs=(p,lanes,candidates)) as ex:
                return list(ex.map(job,specs))
        collected=pool(collect,p["origins"],False)
        save(out/"collection.json",dict(statuses=Counter(x for x,n in collected),terminalBranches=sum(n for x,n in collected)))
        # Retain one decision per distinct full private history to avoid duplicating the opening.
        seen=set();records=[]
        for f in sorted((out/"forks").glob("*.json")):
            d=read(f)
            if d["status"]=="complete":
                key=(d["spec"]["white"],tuple(d["views"]),tuple(sorted(d["own"].items())))
                if key not in seen:records.append(d);seen.add(key)
        assert len(records)>=p["minDistinct"],"Insufficient independent decision supply"
        fits=[fit(p,records,k) for k in p["repeatsCompared"]]
        save(out/"fits.json",dict(distinct=len(records),fits=fits))
        result=compare(pool(evaluate,p["evaluations"],True))
        for name,h in pins.items():assert sha(ROOT/name)==h,name
        save(out/"result.json",dict(opponents=result,
             advance=all(x["K8Contrasts"]["start"]["interval95"][0]>0 and x["K8Contrasts"]["K1"]["delta"]>=0 for x in result.values())))


if __name__=="__main__":
    ap=argparse.ArgumentParser();ap.add_argument("--plan",type=Path,required=True)
    main(ap.parse_args().plan.resolve())

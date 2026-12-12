"""Seal two-ply private search decisions without opening any terminal branch results."""
import json
from pathlib import Path
import sys
import time

import numpy as np
import torch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.branch_iteration.private_dynamics_fit import action, digest, EMPTY, SYMBOLS, SWAP
from benchmarks.compute_slot import compute_slot
from research.private_event_search import EventPlayer, response_event


def tokens(view,white):
    ids=SYMBOLS[np.frombuffer(view.encode("ascii"),dtype=np.uint8)]
    assert ids.shape==(64,) and ids.max()<14
    return ids if white else SWAP[ids[np.arange(64)^56]]


def decide_max(moves,preferences,native=None):
    return min(moves,key=lambda m:(-preferences[m],m!=native,m))


def state(model,views,moves,window):
    obs=torch.tensor(np.array(views[-window:])[None],dtype=torch.long)
    past=torch.tensor(np.array(moves[-window:])[None],dtype=torch.long)
    return model.encode(obs,past,torch.tensor([obs.shape[1]]))[0]


def preferences(model,h,actions):
    logits=model.policy(h).split((64,64,5),-1)
    return sum(s[0,actions[:,i]] for i,s in enumerate(logits))


@torch.inference_mode()
def choose(model,private,branches,window):
    white=private["side"]=="white"
    views=[tokens(v,white) for v in private["observations"]]
    prev=[EMPTY]+[action(private["ownMoves"].get(str(i)),white) for i in range(len(views)-1)]
    root=state(model,views,prev,window)
    menu=sorted(branches["draws"])
    moves=torch.tensor([action(m,white) for m in menu])
    masses,returns=model.predict(root.expand(len(menu),-1),moves)
    direct=dict(zip(menu,preferences(model,root,moves).tolist(),strict=True))
    before=dict(zip(menu,(masses*returns).sum(-1).tolist(),strict=True))
    planned={}
    uniform={}
    support={}
    for i,m in enumerate(menu):
        by_event=np.zeros(4)
        counts=np.zeros(4,dtype=int)
        for draw in branches["draws"][m]:
            after,reply=[tokens(v,white) for v in draw["views"]]
            value=draw["points"]
            terminal=value is not None
            y=response_event(torch.tensor(np.stack([after,reply])[None]),torch.tensor([terminal])).item()
            if not terminal:
                future=state(model,views+[after,reply],prev+[action(m,white),EMPTY],window)
                available=torch.tensor([action(a,white) for a in draw["legal"]])
                index=preferences(model,future,available).argmax().item()
                probs,conditional=model.predict(future,available[index:index+1])
                value=(probs*conditional).sum().item()
            by_event[y]+=draw["count"]*value
            counts[y]+=draw["count"]
        fallback=returns[i].numpy().copy()
        cond=np.divide(by_event,counts,out=fallback,where=counts>0)
        planned[m]=float(masses[i].numpy()@cond)
        uniform[m]=float(by_event.sum()/counts.sum()) if counts.sum() else before[m]
        support[m]=dict(counts=counts.tolist(),mass=masses[i].tolist(),value=cond.tolist())
    values=dict(direct=direct,afterstate=before,uniform=uniform,planner=planned)
    picks={k:decide_max(menu,v,branches["native"]) for k,v in values.items()}
    return dict(picks=picks,values=values,support=support)


def run(path):
    p=json.loads(path.read_text())
    out=ROOT/p["output"]
    sim=json.loads((out/"simulation.json").read_text())
    assert sim["data"]==digest(out/"imagined-views.json")
    draws=json.loads((out/"imagined-views.json").read_text())
    origin=ROOT/json.loads((ROOT/p["expertProtocol"]).read_text())["discovery"]
    q=json.loads((ROOT/p["query"]).read_text())
    fit=json.loads((out/"fit.json").read_text())
    torch.set_num_threads(2)
    rows={}
    for name in ("primary","replica","action-blind"):
        model=EventPlayer(p["hidden"],name=="action-blind")
        ckpt=out/(name+".pt")
        assert digest(ckpt)==fit["arms"][name]["hash"]
        model.load_state_dict(torch.load(ckpt,weights_only=True))
        rows[name]={}
        for gid,b in draws.items():
            h=json.loads((origin/gid/(q[gid][0]["side"]+"-private.json")).read_text())
            start=time.monotonic()
            row=choose(model,h,b,p["window"])
            row["seconds"]=time.monotonic()-start
            rows[name][gid]=row
    with (out/"choices.json").open("x") as f:
        json.dump(rows,f)
    changes={n:{k:sum(r["picks"][k]!=draws[g]["native"] for g,r in panel.items()) for k in ("direct","afterstate","uniform","planner")} for n,panel in rows.items()}
    report=dict(changes=changes,positions=len(draws),decisionsSha256=digest(out/"choices.json"),
                code=digest(Path(__file__)),forecastGate=fit["forecastGate"],
                protocol=digest(path),simulation=sim)
    with (out/"freeze.json").open("x") as f: json.dump(report,f,indent=2)
    print(json.dumps(report))


if __name__=="__main__":
    with compute_slot("seal decisions from private observation and simulated outcomes"):
        run(Path(sys.argv[1]).resolve())

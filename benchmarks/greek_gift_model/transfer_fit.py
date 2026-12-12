"""Adapt the same frozen spatial policy to Greek Gift and to its historical opponents."""
import argparse
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
import os
import random
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
os.environ.setdefault("CUBLAS_WORKSPACE_CONFIG",":4096:8")
import numpy as np
import torch
from benchmarks.public_policy.learning_data import arrays,weights
from benchmarks.public_policy.learning_fit import predict,setup
from benchmarks.public_policy.learning_model import Policy


def digest(path):
    result = sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            result.update(block)
    return result.hexdigest()


def save(path,value):
    with path.open("x") as f:
        json.dump(value,f,allow_nan=False);f.write("\n")


def load_rows(path):
    with path.open() as f:
        return [json.loads(line) for line in f]


def tensors(rows):
    xs=arrays(rows)
    ys=torch.tensor([r["features"]["legal"].index(r["target"]) for r in rows])
    return xs,ys


def summarize(rows, ensemble):
    action_ids=[r["features"]["legal"].index(r["target"]) for r in rows]
    records={}
    for name,probs in ensemble.items():
        by_game=defaultdict(list)
        for i,r in enumerate(rows):
            m=r["metadata"];t=m["turn"];category="1" if t==1 else "2–6" if t<=6 else "7–12" if t<=12 else "13+"
            legal=r["features"]["legal"];p=probs[i,:len(legal)];target=action_ids[i]
            assert abs(float(p.sum())-1)<2e-5 and (p>0).all()
            order=np.argsort(-p,kind="stable")
            by_game[(m["side"],category,m["game"],m["opponent"],m["held"])].append(
                [-np.log(float(p[target])),float(order[0]==target),float(target in order[:3])])
        records[name]={key:np.mean(values,axis=0) for key,values in by_game.items()}
    assert records["greek"].keys()==records["frozen"].keys()==records["field"].keys()
    scores={};contrasts={};qualified=True
    for side in ("white","black"):
        for phase in ("1","2–6","7–12","13+"):
            for group in ("all","held"):
                keys=[k for k in records["greek"] if k[:2]==(side,phase) and (group=="all" or k[-1])]
                cell=f"{side}-{phase}-{group}"
                scores[cell]={arm:np.mean([rr[k] for k in keys],axis=0).tolist() for arm,rr in records.items()}
                scores[cell]["games"]=len(keys)
                if phase!="13+":
                    continue
                comparisons={}
                for comp in ("field","frozen"):
                    teams=defaultdict(list)
                    for k in keys:
                        teams[k[3]].append(records["greek"][k][0]-records[comp][k][0])
                    pool=list(teams.values());rng=random.Random(85119)
                    sums=np.array([sum(c) for c in pool]);sizes=np.array([len(c) for c in pool])
                    boot=np.asarray(rng.choices(range(len(pool)),k=len(pool)*4000)).reshape(4000,-1)
                    ci=np.quantile(sums[boot].sum(1)/sizes[boot].sum(1),[.025,.975]).tolist()
                    gain=1-scores[cell]["greek"][0]/scores[cell][comp][0]
                    comparisons[comp]=dict(relativeGain=gain,interval=ci,teams=len(pool))
                    qualified &= (gain>=.05 and ci[1]<0) if group=="all" else gain>0
                contrasts[cell]=comparisons
    standalone=qualified and all(scores[f"{side}-13+-all"]["greek"][2]>=.60 for side in ("black","white"))
    return dict(metricOrder=["negativeLogLikelihood","topOne","topThree"],scores=scores,contrasts=contrasts,
                replyPriorQualified=bool(qualified),standaloneGate=bool(standalone))


def main(plan):
    # The remote parent owns the source, compute and GPU locks and aggregate RSS watchdog.
    assert os.environ.get("FOW_GPU_PILOT")=="1" and torch.cuda.device_count()==1
    for name,h in (plan["remoteHashes"]|plan["hashes"]).items():
        assert digest(ROOT/name)==h,name
    out=ROOT/plan["output"]
    out.mkdir(exist_ok=False)
    save(out/"protocol.json",plan)
    path=ROOT/plan["input"]
    counts=json.loads((path/"data.json").read_bytes())["counts"]
    setup()
    torch.cuda.set_per_process_memory_fraction(min(.85,8*1024**3/torch.cuda.get_device_properties(0).total_memory))
    evaluation=load_rows(path/"evaluation.jsonl")
    ex,_=tensors(evaluation)
    predictions=defaultdict(list)
    individual={}
    batch=256;steps=(max(counts["greek"],counts["field"])+batch-1)//batch
    for arm in ("greek","field"):
        rows=load_rows(path/(arm+".jsonl"))
        x,y=tensors(rows)
        w=weights(rows);w/=w.sum()
        del rows
        for pin in plan["models"]:
            seed=pin["seed"];torch.manual_seed(seed);rng=np.random.default_rng(seed)
            init=torch.load(ROOT/pin["path"],map_location="cpu",weights_only=True)
            model=Policy("current").cuda()
            model.load_state_dict(init["state"])
            if arm=="greek":
                predictions["frozen"].append(predict(model,ex,"cuda"))
            optimizer=torch.optim.AdamW(model.parameters(),lr=.0003,weight_decay=.01)
            for epoch in range(8):
                model.train()
                for ix in rng.choice(len(y),size=(steps,batch),p=w):
                    optimizer.zero_grad(set_to_none=True)
                    p=model(*(t[ix].cuda() for t in x))
                    loss=-p[torch.arange(batch,device="cuda"),y[ix].cuda()].log().mean()
                    loss.backward();optimizer.step()
            weights_path=out/f"{arm}-{seed}.pt"
            torch.save(dict(arm="current",seed=seed,epoch=8,state=model.cpu().state_dict()),weights_path)
            predictions[arm].append(predict(model.cuda(),ex,"cuda"))
            save(out/f"{arm}-{seed}-receipt.json",dict(sha256=digest(weights_path),updates=8*steps,rows=len(y),seed=seed,
                 device=torch.cuda.get_device_name(0),runtime=torch.__version__,gpuPeak=torch.cuda.max_memory_allocated()))
            del model,optimizer
        del x,y,w
    for i,pin in enumerate(plan["models"]):
        individual[str(pin["seed"])]=summarize(evaluation,{arm:values[i] for arm,values in predictions.items()})
    ensemble=summarize(evaluation,{arm:np.mean(values,axis=0) for arm,values in predictions.items()})
    save(out/"result.json",dict(individual=individual,ensemble=ensemble,updatesPerFit=8*steps))
    print(ensemble["replyPriorQualified"],ensemble["standaloneGate"],flush=True)


if __name__=="__main__":
    arg=argparse.ArgumentParser();arg.add_argument("--plan",required=True,type=Path)
    main(json.loads(arg.parse_args().plan.read_bytes()))

"""Offline CUDA fit and locked forecast comparison; no game policy entry point."""
import argparse
from collections import defaultdict, Counter
from concurrent.futures import ProcessPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
for name in ("OPENBLAS_NUM_THREADS","MKL_NUM_THREADS","OMP_NUM_THREADS"):
    os.environ[name]="1"

import numpy as np
from benchmarks.v6_simulated_belief.data import extract


def save(path,value):
    tmp=path.with_suffix(".tmp")
    tmp.write_text(json.dumps(value,indent=2,allow_nan=False)+"\n")
    tmp.replace(path)


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def arrays(rows):
    import torch
    return tuple(torch.as_tensor(np.stack([r[key] for r in rows]),device="cuda") for key in ("x","y"))


def forecast_fit(plan,train,valid,out):
    import torch
    from torch.nn import functional as F
    from benchmarks.v6_simulated_belief.model import Belief
    x,y=arrays(train)
    vx,vy=arrays(valid)
    logs=[]
    selected=[]
    for seed in plan["seeds"]:
        torch.manual_seed(seed)
        m=Belief().cuda()
        opt=torch.optim.AdamW(m.parameters(),lr=.0007,weight_decay=.008)
        best=float("inf")
        path=out/f"belief-{seed}.pt"
        for epoch in range(1,plan["epochs"]+1):
            m.train()
            for ids in torch.randperm(len(x),device="cuda").split(plan["batch"]):
                a,b=x[ids],y[ids].long()
                hid=a[:,0]==13
                p=m(a)
                truth=p.gather(2,b[:,:,None]).squeeze(2).clamp_min(1e-9)
                royal=hid&(b==6)
                loss=-truth.log()[hid].mean()-.10*(truth.log()*royal).sum()/royal.sum().clamp_min(1)
                opt.zero_grad(set_to_none=True)
                loss.backward()
                torch.nn.utils.clip_grad_norm_(m.parameters(),2.0)
                opt.step()
            m.eval()
            with torch.inference_mode():
                errors=[]
                for a,b in zip(vx.split(192),vy.split(192)):
                    h=a[:,0]==13
                    error=(m(a)-F.one_hot(b.long(),7)).square().sum(-1)
                    errors.append((error*h).sum(1)/h.sum(1).clamp_min(1))
                score=torch.cat(errors).mean().item()
            if not np.isfinite(score):
                raise ValueError("nonfinite validation Brier")
            if score<best:
                torch.save(m.state_dict(),path)
                best=score
                best_epoch=epoch
            logs.append(dict(seed=seed,epoch=epoch,validationBrier=score))
            save(out/"training.json",logs)
            if epoch==1 or epoch%4==0:
                print("seed",seed,"epoch",epoch,"validation Brier",round(score,5),flush=True)
        selected.append(dict(seed=seed,epoch=best_epoch,validationBrier=best,weights=path.name,sha256=sha(path)))
    save(out/"locked.json",selected)
    return selected


def scores(p,y,h,correction=0):
    """Each position contributes one observation to its game's mean."""
    chosen=p.argmax(-1)
    squared=(p*p).sum(-1)+1-2*np.take_along_axis(p,y[:,:,None],axis=-1).squeeze(-1)
    if correction:
        squared-=(1-(p*p).sum(-1))/(correction-1)
    result=[]
    for i in range(len(y)):
        mask=h[i]
        occ=mask&(y[i]>0)
        king=mask&(y[i]==6)
        result.append(dict(brier=float(squared[i,mask].mean()),
            occupiedAccuracy=float((chosen[i,occ]==y[i,occ]).mean()) if occ.any() else None,
            kingTop1=float(np.argmax(np.where(mask,p[i,:,6],-1))==np.flatnonzero(king)[0]) if king.any() else None,
            hidden=int(mask.sum()),occupied=int(occ.sum()),hiddenKing=bool(king.any())))
    return result


def evaluate(plan,rows,weights,out):
    import torch
    from torch.nn import functional as F
    from research.selfplay.joint_belief import JointBelief,Constraints
    from benchmarks.v6_simulated_belief.model import Belief
    old=JointBelief().cuda().eval()
    with np.load(plan["old"],allow_pickle=False) as w:
        old.load_state_dict({k:torch.tensor(w[k]) for k in w.files})
    models=[]
    for record in weights:
        p=out/record["weights"]
        assert sha(p)==record["sha256"]
        m=Belief().cuda().eval()
        m.load_state_dict(torch.load(p,map_location="cuda",weights_only=True))
        models.append(m)
    draws=plan["draws"]
    rng=torch.Generator(device="cuda").manual_seed(2248203199)
    metrics=[]
    with torch.inference_mode():
        for start in range(0,len(rows),16):
            chunk=rows[start:start+16]
            x,_=arrays(chunk)
            # No target tokens enter either forecast. Free-running the frozen
            # joint decoder estimates the same marginals the new model outputs.
            pred=sum(m(x) for m in models)/len(models)
            def batch(values):
                return torch.as_tensor(np.stack(values),device="cuda").repeat_interleave(draws,0)
            h=batch([r["h"] for r in chunk])
            s=batch([r["s"] for r in chunk])
            fields=[batch([r["cons"][i] for r in chunk]) for i in range(8)]
            tokens,_=old.sample(h,s,Constraints(*fields),generator=rng)
            oldp=F.one_hot(tokens.long().reshape(len(chunk),draws,64),7).float().mean(1)
            y=np.stack([r["y"] for r in chunk])
            mask=x[:,0].cpu().numpy()==13
            base=scores(oldp.cpu().numpy(),y,mask,draws)
            new=scores(pred.cpu().numpy(),y,mask)
            for r,b,n in zip(chunk,base,new):
                metrics.append({**{k:r[k] for k in ("game","family","split","opponent","ply","side")},"old":b,"new":n})
            if start%512==0:
                print("scored",min(start+16,len(rows)),"/",len(rows),flush=True)
    return metrics


def summarize(rows):
    rng=np.random.default_rng(2248203111)
    result=dict(games=len({r["game"] for r in rows}),openings=len({r["family"] for r in rows}),positions=len(rows))
    for key in ("brier","occupiedAccuracy","kingTop1"):
        by_game=defaultdict(list)
        for r in rows:
            if r["old"][key] is not None:
                by_game[r["family"],r["game"]].append([r["old"][key],r["new"][key]])
        if not by_game:
            continue
        by_family=defaultdict(list)
        for (family,_),cases in by_game.items():
            by_family[family].append(np.mean(cases,axis=0))
        families=list(by_family.values())
        sums=np.stack([np.sum(group,axis=0) for group in families])
        counts=np.array([len(group) for group in families])
        center=sums.sum(0)/counts.sum()
        indices=rng.integers(len(families),size=(4000,len(families)))
        means=sums[indices].sum(1)/counts[indices].sum(1)[:,None]
        sign=-1 if key=="brier" else 1
        delta=sign*(means[:,1]-means[:,0])
        result[key]=dict(old=float(center[0]),new=float(center[1]),gain=float(sign*(center[1]-center[0])),
                         ci95=np.quantile(delta,[.025,.975]).tolist(),games=int(counts.sum()))
    return result


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--plan",required=True,type=Path)
    plan=json.loads(parser.parse_args().plan.read_text())
    out=Path(plan["output"])
    out.mkdir(exist_ok=False,parents=True)
    for path,expected in plan["hashes"].items():
        if sha(path)!=expected:
            raise RuntimeError("changed input "+path)
    inventory=json.loads(Path(plan["manifest"]).read_text())["games"]
    start=time.monotonic()
    groups=defaultdict(list)
    # CPU encoding workers are forked before CUDA initialization.
    with ProcessPoolExecutor(max_workers=plan["workers"]) as pool:
        for index,(game,rows) in enumerate(zip(inventory,pool.map(extract,((g,plan) for g in inventory),chunksize=3))):
            for r in rows:
                r.update(game=game["path"],family=game["family"],opponent=game["opponent"],split=game["split"])
            groups[game["split"]].extend(rows)
            if (index+1)%200==0:
                print("encoded games",index+1,"/",len(inventory),flush=True)
    import torch
    if not torch.cuda.is_available():
        raise RuntimeError("study requires Sketch5 CUDA")
    torch.cuda.set_per_process_memory_fraction(.15)
    torch.set_num_threads(1)
    device=torch.cuda.get_device_name(0)
    counts={k:len(v) for k,v in groups.items()}
    print("GPU",device,"positions",counts,flush=True)
    selected=forecast_fit(plan,groups["train"],groups["validation"],out)
    metrics=evaluate(plan,groups["openings"]+groups["opponents"],selected,out)
    save(out/"paired.json",metrics)
    panels={k:summarize([r for r in metrics if r["split"]==k]) for k in ("openings","opponents")}
    opponents={k:summarize([r for r in metrics if r["opponent"]==k]) for k in sorted({r["opponent"] for r in metrics})}
    phases={k:summarize([r for r in metrics if lo<=r["ply"]<hi]) for k,lo,hi in
            (("early",0,25),("middle",25,65),("late",65,256))}
    passed=all(s["brier"]["ci95"][0]>0 and s["kingTop1"]["gain"]>=0 and s["occupiedAccuracy"]["gain"]>=0 for s in panels.values())
    save(out/"report.json",dict(panels=panels,opponents=opponents,phases=phases,passed=passed,selected=selected,
        baselineSha=sha(plan["old"]),cases=counts,device=device,uuid=os.getenv("CUDA_VISIBLE_DEVICES"),torch=torch.__version__,
        gameCounts=dict(Counter(g["split"] for g in inventory)),elapsedSeconds=time.monotonic()-start))
    print("complete, forecast criterion passed:",passed,flush=True)


if __name__=="__main__":
    main()

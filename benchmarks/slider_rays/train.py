"""Fit and export both frozen CNNs on Sketch5, once each."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.submission_composition.study import read, save, sha
from benchmarks.slider_rays.data import dataset
import numpy as np


def train(plan):
    start=time.monotonic()
    out=ROOT/plan["output"]
    out.mkdir(exist_ok=False)
    save(out/"protocol.json",plan)
    for n,h in plan["hashes"].items():
        assert sha(ROOT/n)==h,n
    for n,h in plan["remoteHashes"].items():
        assert sha(ROOT/n)==h,n
    arrays,receipts=dataset()
    save(out/"partition.json",receipts)
    from benchmarks.slider_rays.network import RayNet,planes
    import torch
    from torch.nn import functional as F
    assert torch.cuda.is_available() and torch.cuda.device_count()==1
    torch.cuda.set_per_process_memory_fraction(min(.9,8*1024**3/torch.cuda.get_device_properties(0).total_memory))
    torch.set_num_threads(1)
    torch.backends.cudnn.benchmark=False
    torch.backends.cudnn.deterministic=True
    torch.backends.cuda.matmul.allow_tf32=False
    torch.backends.cudnn.allow_tf32=False
    gpu={k:tuple(torch.from_numpy(z).to("cuda") for z in a) for k,a in arrays.items()}
    summary=dict(splits={k:dict(actions=len(a[0]),games=sum(r["split"]==k for r in receipts),
                       prefixFamilies=len({r["prefix"] for r in receipts if r["split"]==k}),labels=a[2].sum(axis=0).tolist()) for k,a in arrays.items()},
                 device=torch.cuda.get_device_name(),torch=torch.__version__,affinity=sorted(os.sched_getaffinity(0)),runs={})
    print("extracted",summary["splits"],flush=True)
    for mode in ("current","history"):
        torch.manual_seed(114701001)
        model=RayNet().to("cuda")
        optimizer=torch.optim.AdamW(model.parameters(),lr=.001)
        shuffle=np.random.default_rng(114701001)
        logs=[]
        x,loc,y=gpu["training"]
        for epoch in range(5):
            model.train()
            for ix in np.array_split(shuffle.permutation(len(y)),(len(y)+383)//384):
                idx=torch.as_tensor(ix,device="cuda")
                where=loc[idx]
                target=y[idx].float()
                logits=model(planes(x[idx],where,mode=="history"),where)
                losses=F.binary_cross_entropy_with_logits(logits,target,reduction="none").mean(0)
                loss=losses[0]+losses[1:].mean()
                assert torch.isfinite(loss)
                optimizer.zero_grad(set_to_none=True)
                loss.backward()
                optimizer.step()
            with torch.no_grad():
                vx,vl,vy=gpu["validation"]
                batches=[model(planes(a,b,mode=="history"),b).sigmoid() for a,b in zip(vx.split(384),vl.split(384))]
                err=(torch.cat(batches)-vy.float()).square().mean(0).cpu().tolist()
            logs.append(err)
            print(mode,epoch+1,err[0],flush=True)
        model.eval()
        target=out/(mode+".npz")
        with target.open("xb") as handle:
            np.savez_compressed(handle,**{k:v.detach().cpu().numpy() for k,v in model.state_dict().items()})
        x,loc,y=gpu["test"]
        with torch.no_grad():
            predictions=torch.cat([model(planes(a,b,mode=="history"),b).sigmoid() for a,b in zip(x.split(384),loc.split(384))])
            test_brier=(predictions-y.float()).square().mean(0).cpu().tolist()
            sample_idx=np.linspace(0,len(y)-1,96,dtype=int)
            check=out/(mode+"-parity.npz")
            with check.open("xb") as handle:
                np.savez_compressed(handle,packed=x[sample_idx].cpu().numpy(),squares=loc[sample_idx].cpu().numpy(),
                                    predicted=predictions[sample_idx].cpu().numpy())
        summary["runs"][mode]=dict(weights=sha(target),parity=sha(check),validationEpochs=logs,finalTestBrier=test_brier)
    summary.update(completed=True,seconds=time.monotonic()-start,peakGpuBytes=torch.cuda.max_memory_allocated(),
                   plan=sha(Path(args.plan)),partition=sha(out/"partition.json"))
    save(out/"training.json",summary)
    print("completed",summary["seconds"],flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--plan",required=True)
    args=parser.parse_args()
    train(read(args.plan))

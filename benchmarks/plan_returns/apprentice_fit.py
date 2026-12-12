"""Train matched legal-move attention policies and score frozen models on native openings."""
import argparse
from collections import defaultdict
import json
import os
from pathlib import Path
import sys
from time import monotonic

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import numpy as np
import torch
from torch.nn import functional as F
from benchmarks.submission_composition.study import read,save,sha
from research.search_apprentice import Apprentice

ARMS=("native-only","elite-transfer")


class Dataset:
    def __init__(self,path,device):
        with np.load(path,allow_pickle=False) as archive:
            data={k:archive[k] for k in archive.files}
        self.length=data["length"].astype(np.int64)
        self.start=np.r_[0,np.cumsum(self.length)[:-1]]
        self.game=data["game"]
        self.ids=np.unique(self.game)
        self.groups=[np.flatnonzero(self.game==i) for i in self.ids]
        assert all(np.all(np.diff(group)==1) for group in self.groups)
        self.lo=np.array([g[0] for g in self.groups])
        self.size=np.array(list(map(len,self.groups)))
        self.device=device
        self.t={k:torch.as_tensor(v,device=device) for k,v in data.items() if k!="game"}

    def sample(self,rng,batch):
        group=rng.integers(len(self.lo),size=batch)
        return self.lo[group]+rng.integers(self.size[group])

    def batch(self,ids):
        n=self.length[ids]
        offset=np.arange(n.max())[None,:]
        which=self.start[ids,None]+np.minimum(offset,n[:,None]-1)
        tensor=lambda v:torch.as_tensor(v,device=self.device)
        inds=tensor(ids); flat=tensor(which)
        t=self.t
        inputs=(t["tokens"][inds],t["context"][inds].float()/64.,t["actions"][flat])
        return inputs,tensor(offset<n[:,None]),t["risk"][flat].float(),t["actual"][flat],t["label"][inds].long(),t["eligible"][inds],t["value"][inds].float(),t["ply"][inds]


def train(p,arm,data,out):
    torch.manual_seed(p["seed"])
    rng=np.random.default_rng(p["seed"])
    model=Apprentice().cuda()
    opt=torch.optim.AdamW(model.parameters(),lr=.0004,weight_decay=.01)
    started=monotonic()
    with (out/(arm+"-training.jsonl")).open("x",buffering=1) as log:
        for stage in (0,1):
            d=data["public" if stage==0 and arm=="elite-transfer" else "train"]
            for step in range(p["stageSteps"]):
                inputs,mask,risk,_,label,eligible,target,_=d.batch(d.sample(rng,p["batch"]))
                logits,pred,val=model(*inputs)
                action=F.cross_entropy(logits.masked_fill(~mask,-torch.inf),label,reduction="none")
                pi=(action*eligible).sum()/eligible.sum().clamp_min(1)
                known=mask & (risk>=0)
                losses=F.binary_cross_entropy_with_logits(pred,risk.clamp_min(0),reduction="none")
                danger=((losses*known).sum(1)/known.sum(1).clamp_min(1)).mean()
                loss=pi+.50*danger+.25*F.binary_cross_entropy_with_logits(val,target)
                opt.zero_grad(set_to_none=True)
                loss.backward()
                norm=torch.nn.utils.clip_grad_norm_(model.parameters(),5.,error_if_nonfinite=True)
                opt.step()
                if (step+1)%100==0 or not step:
                    row=dict(stage=stage,step=step+1,loss=float(loss.detach()),norm=float(norm),seconds=monotonic()-started)
                    log.write(json.dumps(row)+"\n")
    file=out/(arm+".pt")
    torch.save(model.cpu().state_dict(),file)
    return dict(arm=arm,updates=p["stageSteps"]*2,seconds=monotonic()-started,sha256=sha(file),
                parameters=sum(w.numel() for w in model.parameters()))


@torch.inference_mode()
def score(model,d,sources):
    # Count terminal outcomes, risk, imitation, and actual exposure with separate denominators.
    rows=[]
    for start in range(0,len(d.game),128):
        ids=np.arange(start,min(start+128,len(d.game)))
        inputs,mask,risk,actual,label,eligible,target,ply=d.batch(ids)
        pi,hat,val=model(*inputs)
        played=model.played(pi,hat,mask)
        rank=played.argsort(dim=1,descending=True,stable=True)
        i=torch.arange(len(ids),device=played.device)
        selected=rank[:,0]
        nll=-played.log_softmax(1)[i,label]
        truth=actual[i,selected].float()
        exposure=actual[i,label].float()
        record=torch.stack((ply,eligible,(selected==label),(rank[:,:3]==label[:,None]).any(1),nll,truth,exposure,
                           (val.sigmoid()-target).square(),((hat.sigmoid()-actual.float()).square()*mask).sum(1)/mask.sum(1)),dim=1).cpu().numpy()
        assert np.isfinite(record).all()
        for pos,stats in zip(ids,record):
            rows.append([int(d.game[pos]),*stats.tolist()])
    by_family=defaultdict(list)
    for row in rows:
        by_family[sources[row[0]]["group"]].append(row)
    def aggregate(records,choice):
        a=np.array(records)
        if choice=="postopening":
            a=a[(a[:,1]>=8)&(a[:,2]>0)]
        elif choice=="emergency":
            a=a[a[:,2]==0]
        if not len(a):
            return None
        return dict(n=len(a),top1=float(a[:,3].mean()),top3=float(a[:,4].mean()),nll=float(a[:,5].mean()),
                    chosenExposure=float(a[:,6].mean()),teacherExposure=float(a[:,7].mean()),
                    valueBrier=float(a[:,8].mean()),riskBrier=float(a[:,9].mean()))
    phases=("postopening","emergency","all")
    return dict(totals={k:aggregate(rows,k) for k in phases},families={g:aggregate(v,"postopening") for g,v in by_family.items()})


def main(path):
    cfg=read(path)
    p=read(ROOT/cfg["parent"])
    data=ROOT/p["dataOutput"]
    out=ROOT/p["fitOutput"]
    assert os.environ.get("FOW_GPU_PILOT")=="1" and torch.cuda.is_available()
    for f,h in cfg["hashes"].items():
        assert sha(ROOT/f)==h,f
    out.mkdir(exist_ok=False)
    save(out/"protocol.json",cfg)
    review=read(data/"review.json")
    torch.set_num_threads(2)
    torch.set_float32_matmul_precision("high")
    torch.cuda.set_per_process_memory_fraction(min(1.,8*1024**3/torch.cuda.get_device_properties(0).total_memory))
    save(out/"hardware.json",dict(torch=torch.__version__,device=torch.cuda.get_device_name(),cpus=sorted(os.sched_getaffinity(0))))
    def load(k):
        file=data/(k+".npz")
        assert sha(file)==review["splits"][k]["sha256"]
        return Dataset(file,"cuda")
    train_data={k:load(k) for k in ("train","public")}
    models=[train(p,arm,train_data,out) for arm in ARMS]
    save(out/"checkpoints.json",models)
    del train_data
    torch.cuda.empty_cache()
    sources=read(data/"sources.json")
    results={}; held={}
    for split in ("validation","test"):
        d=load(split)
        results[split]={}
        for item in models:
            arm=item["arm"]; file=out/(arm+".pt")
            assert sha(file)==item["sha256"]
            model=Apprentice().cuda()
            model.load_state_dict(torch.load(file,map_location="cuda",weights_only=True));model.eval()
            report=score(model,d,sources[split])
            if split=="test":
                held[arm]=report["families"]
            results[split][arm]=report["totals"]
            save(out/(arm+"-"+split+".json"),report)
    families=sorted(g for g,v in held["native-only"].items() if v)
    diffs=np.array([[held["elite-transfer"][g][k]-held["native-only"][g][k] for k in ("top3","chosenExposure","nll")] for g in families])
    draws=np.random.default_rng(p["seed"]+1).integers(len(diffs),size=(10000,len(diffs)))
    save(out/"review.json",dict(metrics=results,independentTestFamilies=len(families),pairedMean=diffs.mean(0).tolist(),
         paired95=np.quantile(diffs[draws].mean(1),[.025,.975],axis=0).tolist(),fields=["top3","chosenExposure","nll"],
         checkpointHashes={i["arm"]:i["sha256"] for i in models},liveGames=0))


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--plan",type=Path,required=True)
    main(parser.parse_args().plan)

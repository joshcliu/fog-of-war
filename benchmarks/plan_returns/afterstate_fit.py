"""Train matched private search-free policies with and without candidate transitions."""
from collections import Counter
from pathlib import Path
import json
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import numpy as np
import torch
from torch import nn
from torch.nn import functional as F
from benchmarks.compute_slot import compute_slot
from benchmarks.plan_returns.afterstate_data import PLAN
from benchmarks.submission_composition.study import read,save,sha
from research.afterstate_geometry import CONTEXT_SIZE, GeometryModel


class Policy(nn.Module):
    def __init__(self,width):
        super().__init__()
        self.actions=nn.Embedding(CONTEXT_SIZE,8)
        self.block=nn.Embedding(120,4)
        self.memory=nn.Embedding(200,4)
        self.hidden=nn.Linear(5*8+32*8,width)
        self.out=nn.Linear(width,2)

    def forward(self,ctx,rays):
        move=self.actions(ctx).flatten(1)
        geometry=torch.cat((self.block(rays[:,:,0]),self.memory(rays[:,:,1])),-1).flatten(1)
        return self.out(F.relu(self.hidden(torch.cat((move,geometry),1))))


class Split:
    def __init__(self,path):
        with np.load(path,allow_pickle=False) as src:
            self.data={k:src[k] for k in src.files}
        self.lengths=np.diff(self.data["start"])

    def batch(self,indices,key):
        d=self.data
        size=self.lengths[indices]
        pos=np.arange(size.max())
        valid=pos[None,:]<size[:,None]
        chosen=(d["start"][indices,None]+pos[None,:])[valid]
        return (torch.from_numpy(d["ctx"][chosen].astype(np.int64)),
                torch.from_numpy(d[key][chosen].astype(np.int64)),
                torch.from_numpy(d["risk"][chosen].astype(np.float32)),torch.from_numpy(valid),
                torch.from_numpy(d["label"][indices]),torch.from_numpy(size))

    def __len__(self):
        return len(self.lengths)


def objectives(net,batch,joint):
    ctx,rays,target,mask,labels,sizes=batch
    pred=net(ctx,rays)
    expert=pred[:,0].new_full(mask.shape,-1e20).masked_scatter(mask,pred[:,0])
    policy_loss=F.cross_entropy(expert,labels)
    risk_loss=F.binary_cross_entropy_with_logits(pred[:,1],target,reduction="none")
    risk_weight=(1./sizes.float()).repeat_interleave(sizes)
    loss=policy_loss+((risk_weight*risk_loss).sum()/len(sizes) if joint else 0.)
    played=pred[:,0]-F.softplus(pred[:,1]) if joint else pred[:,0]
    logits=expert.masked_scatter(mask,played)
    return loss,pred,logits


def evaluate(net,data,key,joint,portable,batch_size):
    metrics=Counter();records=[];parity_checks=0
    with torch.no_grad():
        for first in range(0,len(data),batch_size):
            ids=np.arange(first,min(len(data),first+batch_size))
            batch=data.batch(ids,key)
            ctx,rays,target,mask,label,sizes=batch
            _,pred,logits=objectives(net,batch,joint)
            indices=torch.arange(len(ids))
            nll=-logits.log_softmax(1)[indices,label]
            order=logits.argsort(dim=1,descending=True,stable=True)
            right=(order[:,:3]==label[:,None]).any(1)
            briers=((pred[:,1].sigmoid()-target)**2)
            risk=torch.zeros(mask.shape).masked_scatter(mask,briers).sum(1)/sizes
            harmful=torch.zeros(mask.shape).masked_scatter(mask,target)[indices,order[:,0]]
            # Keep every menu finite for expert likelihood, including observed losing demonstrations.
            metrics.update(n=len(ids),crossEntropy=nll.sum().item(),top3=int(right.sum()),
                           topMoveLoss=int(harmful.sum()),riskBrier=risk.sum().item())
            logs=F.log_softmax(logits,dim=1)[indices,order[:,0]]
            for j,i in enumerate(ids):
                records.append(dict(game=str(data.data["game"][i]),ply=int(data.data["ply"][i]),
                        first=int(order[j,0]),expert=int(label[j]),top3=bool(right[j]),
                        chosenExposesKing=bool(harmful[j]),chosenLogp=float(logs[j]),nll=float(nll[j]),risk=float(risk[j])))
            n=int(sizes[0]);a=ctx[:n].numpy();b=rays[:n].numpy()
            h=portable.heads(a,b)
            assert np.allclose(h,pred[:n].numpy(),atol=4e-5)
            assert np.allclose(portable.rank(h),logits[0,:n].numpy(),atol=4e-5)
            parity_checks+=n
    return dict(decisions=metrics["n"],expertNll=metrics["crossEntropy"]/metrics["n"],
                top3=metrics["top3"]/metrics["n"],kingBrier=metrics["riskBrier"]/metrics["n"] if joint else None,
                topMoveExposure=metrics["topMoveLoss"]/metrics["n"],portableLogitsChecked=parity_checks),records


def fit(p,out,data,seed,arm):
    projected=arm!="before-joint"
    joint=arm!="after-imitation"
    key="after" if projected else "before"
    torch.manual_seed(seed)
    net=Policy(p["width"])
    optimizer=torch.optim.AdamW(net.parameters(),lr=p["learnRate"])
    order=np.random.default_rng(seed)
    folder=out/f"{seed}-{arm}"
    folder.mkdir(exist_ok=False)
    for epoch in range(p["epochs"]):
        seq=order.permutation(len(data["train"]))
        for first in range(0,len(seq),p["batch"]):
            batch=data["train"].batch(seq[first:first+p["batch"]],key)
            loss,_,_=objectives(net,batch,joint)
            assert torch.isfinite(loss)
            optimizer.zero_grad();loss.backward()
            torch.nn.utils.clip_grad_norm_(net.parameters(),3.);optimizer.step()
        print(seed,arm,"epoch",epoch+1,flush=True)
    path=folder/"player.npz"
    np.savez_compressed(path,projected=projected,joint=joint,**{k:v.detach().numpy() for k,v in net.state_dict().items()})
    portable=GeometryModel(path)
    metrics={}
    for split in ("validation","test"):
        metrics[split],rows=evaluate(net,data[split],key,joint,portable,p["batch"])
        with (folder/(split+".jsonl")).open("x") as stream:
            for r in rows: stream.write(json.dumps(r)+"\n")
    record=dict(metrics=metrics,weights=sha(path),spec=arm,fitSeed=seed)
    save(folder/"review.json",record)
    return record


def qualifies(panels,seed):
    result={}
    for s in ("validation","test"):
        a,b,c=[panels[f"{seed}-{k}"]["metrics"][s] for k in ("after-joint","before-joint","after-imitation")]
        result[s]=dict(nllGain=b["expertNll"]-a["expertNll"],riskGain=b["kingBrier"]-a["kingBrier"],
                       top3MinusImitation=a["top3"]-c["top3"])
    return dict(splits=result,passed=all(r["nllGain"]>=.02 and r["riskGain"]>0 and r["top3MinusImitation"]>=-.02
                                         for r in result.values()))


def main():
    p=read(PLAN);out=ROOT/p["output"]
    prep=read(out/"data-review.json")
    assert read(out/"protocol.json")==p and sha(ROOT/"research/afterstate_geometry.py")==prep["geometrySource"]
    for name,digest in prep["arrays"].items(): assert sha(out/(name+".npz"))==digest
    torch.set_num_threads(4);torch.set_num_interop_threads(1)
    data={s:Split(out/(s+".npz")) for s in p["families"]}
    panels={}
    for seed in p["fitSeeds"]:
        for arm in ("after-joint","before-joint","after-imitation"):
            panels[f"{seed}-{arm}"]=fit(p,out,data,seed,arm)
    gates={str(s):qualifies(panels,s) for s in p["fitSeeds"]}
    save(out/"offline-review.json",dict(panels=panels,gates=gates,eligible=all(g["passed"] for g in gates.values()),
         code=sha(Path(__file__)),protocol=sha(PLAN),dataReview=sha(out/"data-review.json")))
    print(json.dumps(gates),flush=True)


if __name__=="__main__":
    with compute_slot("private afterstate policy fits"):
        main()

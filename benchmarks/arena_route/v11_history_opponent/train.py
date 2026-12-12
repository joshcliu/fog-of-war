import hashlib
import json
import time
import numpy as np
import torch
from torch import nn


class HistoryPolicy(nn.Module):
    """Bounded multiplicative correction to the shipped legal-move probabilities."""
    def __init__(self):
        super().__init__()
        self.piece = nn.Embedding(15, 4)
        self.register_buffer("squares",torch.arange(64))
        self.trunk = nn.Sequential(nn.Conv2d(9*4+2,32,3,padding=1),nn.SiLU(),
                                   nn.Conv2d(32,32,3,padding=1),nn.SiLU())
        self.promotion = nn.Embedding(5,4)
        self.score = nn.Sequential(nn.Linear(32*3+5,32),nn.SiLU(),nn.Linear(32,1))
        nn.init.zeros_(self.score[-1].weight)
        nn.init.zeros_(self.score[-1].bias)

    def forward(self,x,previous,moves,prior,legal):
        b=x.shape[0]
        emb=self.piece(x.long()).permute(0,1,3,2).reshape(b,-1,8,8)
        has_prev=previous.ne(32767)[:,None]
        source=(self.squares[None,:]==(previous[:,None]&63)) & has_prev
        dest=(self.squares[None,:]==((previous[:,None]>>6)&63)) & has_prev
        features=torch.cat([emb,torch.stack((source,dest),1).reshape(b,2,8,8)],1)
        h=self.trunk(features).flatten(2).transpose(1,2)
        batch=torch.arange(b,device=x.device)[:,None]
        src=h[batch,moves&63]; dst=h[batch,(moves>>6)&63]
        context=h.mean(1)[:,None].expand_as(src)
        logbase=prior.clamp_min(1.e-12).log()
        delta=2*self.score(torch.cat([src,dst,context,self.promotion(moves>>12),
                                     logbase.clamp_min(-12).unsqueeze(-1)],-1)).squeeze(-1).tanh()
        w=(logbase+delta).masked_fill(~legal,-torch.inf).softmax(-1)
        return .9*w+.1*legal/legal.sum(-1,keepdim=True)


def load(path,device):
    with np.load(path) as d:
        return {k:torch.as_tensor(np.array(d[k]),device=device) for k in d.files}


def losses(model,data,index):
    x,p,m,b,l,e=[data[k][index] for k in ("x","previous","moves","prior","legal","same")]
    gold=data["meta"][index,0].long()
    stock=.9*b+.1*l/l.sum(-1,keepdim=True)
    q=model(x,p,m.long(),b,l)
    def nll(prob):
        return -prob.clamp_min(1e-12).log()
    sel=gold[:,None]
    return torch.stack([nll(q.gather(1,sel)).flatten(),nll(stock.gather(1,sel)).flatten(),
                        nll((q*e).sum(-1)),nll((stock*e).sum(-1)),
                        (q.argmax(-1)==gold).float(),(stock.argmax(-1)==gold).float()],1)


def measure(model,data,seed,full):
    model.eval()
    with torch.no_grad():
        vals=torch.cat([losses(model,data,idx) for idx in torch.arange(len(data["x"]),device=data["x"].device).split(256)]).cpu().numpy()
    meta=data["meta"].cpu().numpy()
    def subset(mask):
        indices=np.flatnonzero(mask)
        if not len(indices):
            return {"games":0,"families":0}
        groupids=meta[indices,1]
        gids,idx=np.unique(groupids,return_inverse=True)
        count=np.bincount(idx)
        agg=np.stack([np.bincount(idx,weights=vals[indices,i])/count for i in range(vals.shape[1])],1)
        game_to_family={g:f for g,f in meta[indices,1:3]}
        group=np.array([game_to_family[g] for g in gids])
        keys,inv=np.unique(group,return_inverse=True)
        means=agg.mean(0)
        continuing=indices[meta[indices,6].astype(bool)]
        if len(continuing):
            _,obs_idx=np.unique(meta[continuing,1],return_inverse=True)
            obs_count=np.bincount(obs_idx)
            for col in (2,3):
                means[col]=np.mean(np.bincount(obs_idx,weights=vals[continuing,col])/obs_count)
        else:
            means[2:4]=np.nan
        out=dict(zip(("model_move_nll","stock_move_nll","model_observation_nll","stock_observation_nll",
                      "model_top1","stock_top1"),map(float,means)))
        out.update(games=len(gids),decisions=len(indices),continuing_decisions=len(continuing),families=len(keys))
        if full:
            rng=np.random.default_rng(seed); points=[]
            diffs=np.bincount(inv,weights=agg[:,0]-agg[:,1]); counts=np.bincount(inv)
            for _ in range(5000):
                s=rng.integers(len(keys),size=len(keys))
                points.append(diffs[s].sum()/counts[s].sum())
            out["move_nll_delta_ci95"]=np.quantile(points,[.025,.975]).tolist()
        return out
    result={"all":subset(np.ones(len(vals),dtype=bool))}
    if full:
        result.update(heldout_team_mover=subset(meta[:,4]==1),opening=subset(meta[:,5]<16),
                      post_opening=subset(meta[:,5]>=16),white_mover=subset(meta[:,5]%2==0),black_mover=subset(meta[:,5]%2==1))
    return result


def fit(out,seed):
    if not torch.cuda.is_available():
        raise RuntimeError("CUDA required; refusing a CPU substitute")
    torch.manual_seed(seed)
    rng=np.random.default_rng(seed)
    torch.backends.cudnn.benchmark=False
    torch.backends.cudnn.deterministic=True
    device=torch.device("cuda:0")
    train=load(out/"train.npz",device); val=load(out/"val.npz",device)
    model=HistoryPolicy().to(device); opt=torch.optim.AdamW(model.parameters(),lr=.001)
    with torch.no_grad():
        initial=losses(model,train,torch.arange(min(64,len(train["x"])),device=device))
        if (initial[:,0]-initial[:,1]).abs().max().item()>5.e-5:
            raise RuntimeError("Zero residual did not reproduce stock")
    print("training on",torch.cuda.get_device_name(0),sum(p.numel() for p in model.parameters()),"parameters",flush=True)
    best=float("inf")
    for epoch in range(1,5):
        model.train()
        ix=torch.as_tensor(rng.permutation(len(train["x"])),device=device)
        for idx in ix.split(128):
            loss=losses(model,train,idx)[:,0].mean()
            opt.zero_grad(set_to_none=True)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(),2.)
            opt.step()
        scores=measure(model,val,seed,False)["all"]
        metric=scores["model_move_nll"]
        if not np.isfinite(metric):
            raise RuntimeError("Nonfinite validation likelihood")
        if metric<best:
            torch.save({"epoch":epoch,"seed":seed,"weights":model.state_dict()},out/"best.pt")
            best=metric
        with (out/"validation.jsonl").open("a") as f:
            print(json.dumps(dict(epoch=epoch,unix=time.time(),metrics=scores)),file=f)
        print("epoch",epoch,scores,flush=True)
    del train,val
    winning=torch.load(out/"best.pt",map_location=device,weights_only=True)
    model.load_state_dict(winning["weights"])
    outcome=measure(model,load(out/"test.npz",device),seed,True)
    all_scores=outcome["all"]; held=outcome["heldout_team_mover"]
    gates={"relative_move_nll":all_scores["model_move_nll"]<=.99*all_scores["stock_move_nll"],
           "paired_nll":all_scores["move_nll_delta_ci95"][1]<0,
           "next_observation_nll":all_scores["model_observation_nll"]<=1.005*all_scores["stock_observation_nll"],
           "heldout_style":held["families"]>=20 and held["model_move_nll"]<held["stock_move_nll"]}
    summary={"stage":"known-parent offline diagnostic","epoch":winning["epoch"],"test":outcome,"gate":gates,
             "eligible_for_posterior_replay":all(gates.values()),
             "model_sha256":hashlib.sha256((out/"best.pt").read_bytes()).hexdigest()}
    (out/"result.json").write_text(json.dumps(summary,indent=2))
    print(json.dumps(summary),flush=True)

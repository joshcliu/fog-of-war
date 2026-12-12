"""Compare whole-trajectory supervision and matched action supervision under the same native search interface."""
import argparse
from collections import Counter,defaultdict
from itertools import combinations
import json
from pathlib import Path
import sys
import numpy as np
import torch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.trajectory_value.data import DIM,ODD,SF,collect,read,digest
from benchmarks.leaf_learning.fit import write

HERE=Path(__file__).resolve().parent


class Value(torch.nn.Module):
    def __init__(self):
        super().__init__()
        self.first=torch.nn.Linear(DIM,32)
        self.last=torch.nn.Linear(32,1)
        self.register_buffer("sign",torch.cat((-torch.ones(ODD),torch.ones(DIM-ODD))))

    def tower(self,x):
        return self.last(self.first(x).tanh()).tanh().squeeze(-1)

    def forward(self,x):
        return .5*x[:,SF]+.25*(self.tower(x)-self.tower(self.sign*x))


def equal_weights(group,unit):
    counts=Counter(zip(group,unit))
    sizes=Counter(k for k,_ in counts)
    return torch.tensor([1./(len(sizes)*sizes[g]*counts[g,i]) for g,i in zip(group,unit)],dtype=torch.float32)


def pairs(panels):
    features=[]; target=[]; family=[]; ids=[]; world_ids=[]; differences=[]; weights=[]; action_id=0
    for p in panels:
        x=p["features"]
        w,a,_=x.shape
        for i in range(a):
            features.extend(x[:,i])
            world_ids.extend([action_id+i]*w)
            weights.extend([(1 if p["side"] else -1)/(2.*w)]*w)
        for i,j in combinations(range(a),2):
            differences.append([action_id+i,action_id+j])
            target.append((p["points"][:,i]-p["points"][:,j]).mean())
            family.append(p["group"]);ids.append(p["key"])
        action_id+=a
    if not differences:
        raise ValueError("No matched private action pairs in training")
    return (torch.tensor(np.array(features)),torch.tensor(world_ids),torch.tensor(weights),torch.tensor(differences),
            torch.tensor(target,dtype=torch.float32),equal_weights(family,ids),action_id)


def fit(data,panels,paired):
    torch.manual_seed(11625)
    net=Value()
    mask=data["split"]=="train"
    x=torch.from_numpy(data["x"][mask]);y=torch.from_numpy(data["y"][mask])
    weights=equal_weights(data["group"][mask],data["game"][mask])
    xs,ids,ws,ij,reward,caseweights,action_count=pairs([p for p in panels if p["split"]=="train"])
    optimizer=torch.optim.AdamW(net.parameters(),lr=.001,weight_decay=.01)
    for _ in range(80):
        optimizer.zero_grad()
        loss=(weights*((net(x)-y)*.5).square()).sum()
        if paired:
            score=torch.zeros(action_count).index_add(0,ids,ws*net(xs))
            error=score[ij[:,0]]-score[ij[:,1]]-reward
            loss=loss+(caseweights*error.square()).sum()
        loss.backward()
        optimizer.step()
    return net.eval()


def run():
    p=read(HERE/"protocol.json");out=ROOT/p["output"]
    with compute_slot("native trajectory and paired action value training"):
        out.mkdir(exist_ok=False)
        write(out/"protocol.json",p)
        torch.set_num_threads(1)
        data,panels,provenance=collect(p)
        write(out/"corpus.json",provenance)
        receipt=dict(rows=len(data["y"]),trajectories=len(provenance["games"]),auditedBranches=sum(len(read(ROOT/"results"/name/"protocol.json")["jobs"]) for name in p["studies"]),
                     inputPins={str(f.relative_to(ROOT)):digest(f) for f in [HERE/"data.py",HERE/"experiment.py",HERE/"protocol.json",ROOT/p["parentModel"],
                              *[ROOT/"results"/name/"review.json" for name in p["studies"]]]})
        print(json.dumps({k:v for k,v in receipt.items() if k!="inputPins"}),flush=True)
        nets={key:fit(data,panels,key=="paired") for key in ("trajectory","paired")}
        coeff=np.array(read(ROOT/p["parentModel"])["weights"])
        def forecast(which,x):
            if which=="stockfish":return x[:,SF]
            if which=="rc1":return np.clip(x[:,SF]+.5*(x[:,:SF+1]@coeff),-1,1)
            with torch.inference_mode():return nets[which](torch.from_numpy(x)).numpy()
        arms=("stockfish","rc1","trajectory","paired")
        mask=data["split"]=="test"
        y=data["y"][mask]
        weights=equal_weights(data["group"][mask],data["game"][mask]).numpy()
        brier={a:float(np.sum(weights*((forecast(a,data["x"][mask])-y)*.5)**2)) for a in arms}
        group={}
        choices=[]
        for panel in panels:
            if panel["split"]!="test":continue
            x=panel["features"]
            w,n,_=x.shape
            row=dict(key=panel["key"],group=panel["group"],actions=panel["actions"],worlds=w,points=panel["points"].tolist(),decisions={})
            for arm in arms:
                values=(1.+(1 if panel["side"] else -1)*forecast(arm,x.reshape(-1,DIM)).reshape(w,n))/2.
                predicted=values.mean(axis=0)
                chosen=int(np.argmax(predicted))
                reward=panel["points"][:,chosen]
                error=np.mean([((predicted[i]-predicted[j])-(panel["points"][:,i]-panel["points"][:,j]).mean())**2
                               for i,j in combinations(range(n),2)])
                row["decisions"][arm]=dict(action=panel["actions"][chosen],predicted=predicted.tolist())
                by_arm=group.setdefault(panel["group"],defaultdict(list))
                by_arm[arm].append([*reward,error])
            choices.append(row)
        if not group: raise ValueError("No privately scoreable held-out decisions")
        summary={};sample={}
        for a in arms:
            sample[a]=np.array([np.mean(group[g][a],axis=0) for g in sorted(group)])
            mean=sample[a].mean(axis=0)
            summary[a]=dict(byOpponent=dict(zip(("misty-resolve","release"),mean[:2])),meanPoints=float(mean[:2].mean()),advantageMSE=float(mean[2]),brier=brier[a])
        rng=np.random.default_rng(11625)
        indexes=rng.integers(len(group),size=(10000,len(group)))
        comparisons={a:np.quantile((sample["paired"][:,:2]-sample[a][:,:2]).mean(axis=1)[indexes].mean(axis=1),[.025,.975]).tolist() for a in ("rc1","trajectory","stockfish")}
        gates=dict(panel=len(group)>=12 and len(choices)>=12,beatsBothControls=summary["paired"]["meanPoints"]>max(summary[a]["meanPoints"] for a in ("trajectory","rc1")),
                   betterActionValues=summary["paired"]["advantageMSE"]<summary["rc1"]["advantageMSE"],
                   beatsStockfishBrier=brier["paired"]<brier["stockfish"])
        models={}
        for name,net in nets.items():
            dest=out/(name+".json")
            write(dest,dict(shape=[DIM,32,1],whiteRelative=True,halfStockfish=True,state={key:v.tolist() for key,v in net.state_dict().items()}))
            models[name]=digest(dest)
        write(out/"held-out-choices.json",choices)
        report=dict(**receipt,scoreByModel=summary,pairedPointDifference95=comparisons,gates=gates,eligible=all(gates.values()),models=models,
                    trainCases=sum(m["split"]=="train" for m in panels),heldOutCases=len(choices),heldOutOpeningGroups=len(group),
                    heldOutRows=int(mask.sum()),heldOutGames=len(set(data["game"][mask])),exclusions=provenance["counts"])
        write(out/"review.json",report)
        print(json.dumps({k:v for k,v in report.items() if k not in ("inputPins","models")}),flush=True)


if __name__=="__main__":run()

"""Train private-position values from entire search-bot games and score simulated leaves."""
from collections import Counter, defaultdict
from pathlib import Path
import argparse
import json
import os
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import numpy as np
import torch
from referee import FowBoard, fow_moves, observation, outcome, position_key
from benchmarks.submission_composition.study import read, save, sha
from research.private_position_value import PrivateMemory, network, normalize


def load_game(item):
    game=read(ROOT/item["path"])
    encoded=[]
    labels=[]
    board=FowBoard()
    reps=Counter({position_key(board):1})
    memories=[PrivateMemory.start(True),PrivateMemory.start(False)]
    for i,frame in enumerate(game["frames"]):
        assert frame["ply"]==i
        for m,k in zip(memories,("white","black"),strict=True):
            assert frame[k]==observation(board,m.side)
            m.observe(frame[k])
        if i+1==len(game["frames"]):
            assert outcome(board,reps)==(game["result"],game["reason"])
            break
        assert outcome(board,reps) is None
        active=memories[i%2]
        if i>=8:
            encoded.append(active.planes())
            labels.append(.5 if game["result"]=="1/2-1/2" else float((game["result"]=="1-0")==active.side))
        move=game["frames"][i+1]["move"]
        assert move in {m.uci() for m in fow_moves(board)}
        active.record_move(move)
        board.push_uci(move)
        reps[position_key(board)]+=1
    assert encoded
    return np.stack(encoded),np.array(labels,np.float32)


def arrays(rows):
    images=[];labels=[];ids=[]
    for i,r in enumerate(rows):
        x,y=load_game(r)
        images.append(x);labels.append(y);ids.append(np.full(len(y),i,dtype=np.int32))
    return np.concatenate(images),np.concatenate(labels),np.concatenate(ids)


def material(x):
    counts=x[:,:12].sum(axis=(2,3),dtype=np.float64)/255.
    values=np.array([1.,3.,3.,5.,9.,0.])
    return np.column_stack((np.ones(len(x)),counts[:,:6]@values/39, counts[:,6:]@values/39,
                            counts[:,11],x[:,24].mean(axis=(1,2))/255.,x[:,28,0,0]/255.,x[:,29,0,0]/255.))


def equal_game(ids):
    return 1./np.bincount(ids)[ids]


def material_forecast(train,test):
    x,y,ids=train
    X=material(x)
    w=equal_game(ids);w/=w.sum()
    penalty=np.eye(X.shape[1])*.001;penalty[0,0]=0.
    coef=np.linalg.solve(X.T@(X*w[:,None])+penalty,X.T@(w*y))
    return np.clip(material(test)@coef,0,1),coef


def leaf_inputs(plan):
    cases=read(ROOT/plan["leaves"])
    raster=[];refs={}
    for id_,c in cases.items():
        p=c["private"]
        mem=PrivateMemory.start(p["side"]=="white")
        for i,v in enumerate(p["observations"]):
            mem.observe(v)
            if str(i) in p["ownMoves"]:
                mem.record_move(p["ownMoves"][str(i)])
        refs[id_]={}
        for a,paths in c["actions"].items():
            indices=[];exact=[]
            for path in paths:
                if "exact" in path:
                    exact.append(path["exact"])
                else:
                    leaf=mem.copy()
                    leaf.record_move(a)
                    for v in path["views"]:leaf.observe(v)
                    indices.append(len(raster));raster.append(leaf.planes())
            refs[id_][a]=(indices,exact)
    return np.stack(raster),refs


def combine_leaves(values,refs):
    return {i:{a:(sum(exact)+float(np.sum(values[ids],dtype=np.float64)))/(len(ids)+len(exact))
               for a,(ids,exact) in actions.items()} for i,actions in refs.items()}


def fit(train,test,leaves,plan,history,seed,folder,device):
    began=time.monotonic()
    x,y,ids=train
    torch.manual_seed(seed)
    torch.cuda.manual_seed_all(seed)
    net=network().to(device)
    optimizer=torch.optim.AdamW(net.parameters(),lr=.0005,weight_decay=.002)
    game_weights=equal_game(ids)
    game_weights*=len(game_weights)/game_weights.sum()
    weights=torch.as_tensor(game_weights,device=device,dtype=torch.float32)
    data=torch.from_numpy(x).to(device);targets=torch.from_numpy(y).to(device)
    rng=np.random.default_rng(seed)
    for epoch in range(plan["epochs"]):
        order=rng.permutation(len(y))
        net.train()
        for start in range(0,len(y),plan["batch"]):
            idx=torch.as_tensor(order[start:start+plan["batch"]],device=device)
            predicted=net(normalize(data[idx],history)).flatten().sigmoid()
            loss=((predicted-targets[idx]).square()*weights[idx]).mean()
            optimizer.zero_grad(set_to_none=True);loss.backward();optimizer.step()
        print(folder.name,epoch+1,round(float(loss.detach().cpu()),5),flush=True)
    folder.mkdir(exist_ok=False)
    torch.save(net.cpu().state_dict(),folder/"model.pt")
    restored=network();restored.load_state_dict(torch.load(folder/"model.pt",weights_only=True,map_location="cpu"))
    restored.to(device).eval()
    def predict(batch):
        values=[]
        with torch.inference_mode():
            for i in range(0,len(batch),384):
                t=torch.from_numpy(batch[i:i+384]).to(device)
                values.extend(restored(normalize(t,history)).flatten().sigmoid().cpu().tolist())
        z=np.array(values)
        assert np.isfinite(z).all() and ((z>=0)&(z<=1)).all()
        return z
    study=predict(test);simulated=predict(leaves)
    save(folder/"checkpoint.json",dict(seed=seed,history=history,seconds=time.monotonic()-began,
                                     sha256=sha(folder/"model.pt"),architecture="private-position-cnn-v1"))
    return study,simulated


def game_scores(predictions,labels,ids):
    return np.bincount(ids,weights=(predictions-labels)**2)/np.bincount(ids)


def connected_groups(rows):
    parents=list(range(len(rows)))
    def root(i):
        while parents[i]!=i:
            parents[i]=parents[parents[i]];i=parents[i]
        return i
    known={}
    for i,r in enumerate(rows):
        for k in (("seed",r["seed"]),("opening",r["family"])):
            j=known.setdefault(k,i);parents[root(i)]=root(j)
    return [root(i) for i in range(len(rows))]


def agreement(candidates,plan):
    spec=read(ROOT/plan["archivePlan"])
    root=ROOT/spec["output"]
    assert read(ROOT/plan["independentArchiveReview"])==read(root/"review.json")
    pay=defaultdict(list)
    for j in spec["jobs"]:
        c=spec["cases"][str(j["parent"])]
        r=read(root/f"branch-{j['index']:04d}"/"result.json")
        assert r["status"]=="complete" and r["job"]==j
        pay[c["id"],j["opponent"],c["actions"][j["action"]]].append(
            .5 if r["result"]=="1/2-1/2" else float((r["result"]=="1-0")==(c["side"]=="white")))
    report={}
    for opp in spec["opponents"]:
        totals=Counter();error=defaultdict(list)
        for c in spec["cases"].values():
            native=c["policy"]["native"];actions=c["actions"];case=c["id"]
            y={a:float(np.mean(pay[case,opp,a])) for a in actions}
            assert all(len(pay[case,opp,a])==spec["repeats"] for a in actions)
            totals["native"]+=y[native]
            for k,m in candidates.items():
                vals=m[case];assert set(vals)==set(actions)
                choice=min(actions,key=lambda a:(-vals[a],a!=native,a));totals[k]+=y[choice]
                gaps=[((vals[a]-vals[b])-(y[a]-y[b]))**2 for i,a in enumerate(actions) for b in actions[i+1:]]
                if gaps:error[k].append(float(np.mean(gaps)))
        report[opp]=dict(pointsOutOf37=dict(totals),actionGapMSE={k:float(np.mean(e)) for k,e in error.items()})
    return report


def run(path):
    p=read(path);design=read(ROOT/p["designPlan"]);out=ROOT/p["output"]
    assert os.environ.get("FOW_GPU_PILOT")=="1" and torch.cuda.is_available()
    out.mkdir(exist_ok=False);save(out/"protocol.json",p)
    pins={**p["hashes"],**p["remoteHashes"]}
    def verify():
        for f,h in pins.items():assert sha(ROOT/f)==h,f
    verify()
    device=torch.device("cuda:0")
    torch.cuda.set_per_process_memory_fraction(min(1.,8*1024**3/torch.cuda.get_device_properties(device).total_memory))
    torch.set_num_threads(3)
    torch.backends.cudnn.benchmark=False;torch.use_deterministic_algorithms(True)
    save(out/"resources.json",dict(device=torch.cuda.get_device_name(device),affinity=sorted(os.sched_getaffinity(0)),
        torchVersion=str(torch.__version__),gpu=subprocess.check_output(["nvidia-smi","--query-gpu=index,name,memory.used,utilization.gpu","--format=csv,noheader"],text=True)))
    games=design["games"];tr=[r for r in games if r["split"]=="train"];va=[r for r in games if r["split"]=="validation"]
    assert len(tr)>=250 and len(va)>=40
    for key in ("family","seed","transcript"):
        assert not {r[key] for r in tr}&{r[key] for r in va}
    train=arrays(tr);test,y,ids=arrays(va)
    leaves,refs=leaf_inputs(p)
    save(out/"supply.json",dict(trainingGames=len(tr),validationGames=len(va),trainingPlies=len(train[1]),
                                validationPlies=len(y),counterfactualObservations=len(leaves),inputs=len(pins)))
    preds={}; values={}; cards={}
    baseline,coef=material_forecast(train,test)
    cards["material"]=game_scores(baseline,y,ids)
    values["material"]=combine_leaves(np.clip(material(leaves)@coef,0.,1.),refs)
    for history,arm in [(False,"current"),(True,"memory")]:
        members=[];imagined=[]
        for seed in design["trainingSeeds"]:
            name=f"{arm}-{seed}"
            a,b=fit(train,test,leaves,design,history,seed,out/name,device)
            cards[name]=game_scores(a,y,ids)
            members.append(a);imagined.append(b)
        preds[arm]=np.mean(members,axis=0)
        cards[arm]=game_scores(preds[arm],y,ids)
        values[arm]=combine_leaves(np.mean(imagined,axis=0),refs)
    save(out/"sealed-action-values.json",values)
    reporting={name:dict(pooled=float(v.mean()),cohorts={cohort:float(v[[i for i,r in enumerate(va) if r["cohort"]==cohort]].mean())
              for cohort in design["validationCohorts"]}) for name,v in cards.items()}
    save(out/"validation-games.json",[dict(path=r["path"],seed=r["seed"],family=r["family"],
         brier={name:float(v[i]) for name,v in cards.items()}) for i,r in enumerate(va)])
    delta=cards["memory"]-cards["current"]; groups=defaultdict(list)
    for k,d in zip(connected_groups(va),delta,strict=True):groups[k].append(d)
    sums=np.array([sum(v) for v in groups.values()]);n=np.array([len(v) for v in groups.values()])
    indices=np.random.default_rng(design["bootstrapSeed"]).integers(0,len(n),(10000,len(n)))
    ci=np.quantile(sums[indices].sum(1)/n[indices].sum(1),[.025,.975]).tolist()
    # Predictions and per-game diagnostics are on disk before the archive outcomes are opened.
    points=agreement(values,p)
    passes=(all(reporting[f"memory-{s}"]["pooled"]<reporting["material"]["pooled"] for s in design["trainingSeeds"])
            and all(reporting["memory"]["cohorts"][k]<reporting["current"]["cohorts"][k] for k in design["validationCohorts"]) and ci[1]<0)
    action_pass=(all(v["pointsOutOf37"]["memory"]>=v["pointsOutOf37"]["native"] for v in points.values())
                 and sum(v["actionGapMSE"]["memory"] for v in points.values())<sum(v["actionGapMSE"]["current"] for v in points.values()))
    verify()
    save(out/"result.json",dict(brier=reporting,paired95=ci,validationGroups=len(groups),archivedActionScores=points,
         passedForecast=bool(passes),passedActionRanking=bool(action_pass),eligibleForProspective=bool(passes and action_pass),
         actionPredictionSha256=sha(out/"sealed-action-values.json"),peakAllocatedMiB=torch.cuda.max_memory_allocated()/2**20))


if __name__=="__main__":
    parser=argparse.ArgumentParser();parser.add_argument("--plan",required=True,type=Path)
    run(parser.parse_args().plan)

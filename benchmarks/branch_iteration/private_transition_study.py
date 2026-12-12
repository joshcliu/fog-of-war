"""Learn action values from actual private transitions without requiring sampled search boards."""
from collections import Counter,defaultdict
from pathlib import Path
import argparse
import json
import os
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import numpy as np
import torch
from benchmarks.branch_iteration.spatial_value_study import material, agreement, equal_game, game_scores
from benchmarks.submission_composition.study import read,save,sha
from research.private_position_value import PrivateMemory
from research.private_action_transition import encode_action, facts, independent_memory, network


def corpus(rows):
    raw=[];labels=[];changes=[];terminated=[];index=[]
    for i,item in enumerate(rows):
        game=read(ROOT/item["path"]);frames=game["frames"]
        memories=[PrivateMemory.start(True),PrivateMemory.start(False)]
        for t,frame in enumerate(frames[:-1]):
            for m,side in zip(memories,("white","black"),strict=True):m.observe(frame[side])
            mem=memories[t%2];color="white" if mem.side else "black";move=frames[t+1]["move"]
            if t>=8:
                x=encode_action(mem,move)
                y=.5 if game["result"]=="1/2-1/2" else float((game["result"]=="1-0")==mem.side)
                done=t+2>=len(frames)-1
                if done:
                    f=np.zeros(13)
                else:
                    after=mem.copy();after.record_move(move);after.observe(frames[t+1][color]);after.observe(frames[t+2][color])
                    f=facts(after.planes())-facts(x)
                raw.append(x);labels.append(y);changes.append(f);terminated.append(done);index.append(i)
            mem.record_move(move)
    return (np.stack(raw),np.array(labels),np.array(changes),np.array(terminated),np.array(index))


def baseline(X,y,indices):
    w=equal_game(indices);w/=w.sum()
    penalty=np.eye(X.shape[1])*.001;penalty[0,0]=0
    return np.linalg.solve(X.T@(X*w[:,None])+penalty,X.T@(w*y))


def after_value(X,change,done,y,coef):
    # Convert normalized count changes into the exact next material-forecast inputs.
    next_X=X.copy()
    material_weights=np.array([8,6,6,10,9,0.])/39.
    next_X[:,1]+=change[:,:6]@material_weights
    next_X[:,2]+=change[:,6:12]@material_weights
    next_X[:,3]+=change[:,11]
    next_X[:,4]+=change[:,12]
    current_plies=np.rint(next_X[:,5]*160.)
    next_X[:,5]=np.rint(255*np.minimum(current_plies+2,160.)/160.)/255.
    return np.where(done,y,np.clip(next_X@coef,0,1))


def learn(train, validation, archive, coef, kind, seed, plan, folder):
    raw,y,change,done,idx=train
    X=material(raw);b=np.clip(X@coef,0,1)
    value=y if kind=="terminal" else after_value(X,change,done,y,coef)
    d=torch.device("cuda")
    data=torch.as_tensor(raw,device=d)
    target=torch.tensor(value-b,dtype=torch.float32,device=d)
    ch=torch.tensor(change,dtype=torch.float32,device=d)
    mask=torch.tensor(~done,dtype=torch.float32,device=d)
    weights=equal_game(idx);weights*=len(idx)/weights.sum()
    weight=torch.as_tensor(weights,device=d,dtype=torch.float32)
    torch.manual_seed(seed);torch.cuda.manual_seed_all(seed)
    rng=np.random.default_rng(seed);net=network().to(d)
    opt=torch.optim.AdamW(net.parameters(),lr=.0005,weight_decay=.002)
    for epoch in range(plan["epochs"]):
        net.train()
        order=rng.permutation(len(raw))
        for start in range(0,len(order),192):
            ids=torch.tensor(order[start:start+192],device=d)
            pred=net(data[ids].float()/255.)
            loss=((pred[:,0]-target[ids]).square()+.1*(pred[:,1:]-ch[ids]).square().mean(1)*mask[ids])
            loss=(loss*weight[ids]).mean()
            opt.zero_grad(set_to_none=True);loss.backward();opt.step()
        print(kind,seed,epoch+1,flush=True)
    path=folder/f"{kind}-{seed}.pt";torch.save(net.cpu().state_dict(),path)
    restored=network();restored.load_state_dict(torch.load(path,map_location="cpu",weights_only=True));restored.to(d).eval()
    def forecast(batch):
        residual=[]
        with torch.inference_mode():
            for start in range(0,len(batch),384):
                x=torch.from_numpy(batch[start:start+384]).to(d).float()/255.
                residual.extend(restored(x)[:,0].cpu().tolist())
        return np.clip(np.clip(material(batch)@coef,0,1)+np.asarray(residual),0,1)
    return forecast(validation),forecast(archive),sha(path)


def run(path):
    plan=read(path);original=read(ROOT/plan["designPlan"]);out=ROOT/plan["output"]
    assert os.environ.get("FOW_GPU_PILOT")=="1" and torch.cuda.is_available()
    out.mkdir(exist_ok=False);save(out/"protocol.json",plan)
    pins={**plan["hashes"],**plan["remoteHashes"]}
    for f,h in pins.items():assert sha(ROOT/f)==h,f
    torch.set_num_threads(3);torch.use_deterministic_algorithms(True)
    torch.cuda.set_per_process_memory_fraction(min(1.,8*1024**3/torch.cuda.get_device_properties(0).total_memory))
    tr=[r for r in original["games"] if r["split"]=="train"];va=[r for r in original["games"] if r["split"]=="validation"]
    assert all(not {r[k] for r in tr}&{r[k] for r in va} for k in ("family","seed","transcript"))
    train=corpus(tr);test=corpus(va)
    base=baseline(material(train[0]),train[1],train[-1]);save(out/"material.json",base.tolist())
    next_y=after_value(material(test[0]),test[2],test[3],test[1],base)
    refs=[];archive_inputs=[]
    previous=read(ROOT/plan["leaves"])
    for name,c in previous.items():
        mem=independent_memory(c["private"])
        for a in sorted(c["actions"]):
            refs.append((name,a));archive_inputs.append(encode_action(mem,a))
    archive_inputs=np.stack(archive_inputs)
    def unflatten(values):
        table=defaultdict(dict)
        for (name,a),v in zip(refs,values,strict=True):table[name][a]=float(v)
        return dict(table)
    naive=np.clip(material(test[0])@base,0,1)
    identity=unflatten(np.clip(material(archive_inputs)@base,0,1))
    for actions in identity.values():
        assert max(actions.values())-min(actions.values())<1e-12
    # The baseline sees identical features for every action at an origin.
    # Assign one shared prediction so numerical roundoff cannot break ties.
    tables={"identity":{case:dict.fromkeys(actions,next(iter(actions.values())))
                        for case,actions in identity.items()}}
    scored={};models={}; predictions={"identity":naive}
    for kind in ("terminal","transition"):
        pred=[];probes=[]
        for seed in plan["seeds"]:
            v,a,h=learn(train,test[0],archive_inputs,base,kind,seed,plan,out)
            models[f"{kind}-{seed}"]=h;pred.append(v);probes.append(a)
        predictions[kind]=np.mean(pred,axis=0);tables[kind]=unflatten(np.mean(probes,axis=0))
    save(out/"sealed-values.json",tables);save(out/"models.json",models)
    for k,v in predictions.items():
        scores=game_scores(v,next_y,test[-1])
        scored[k]={"nextForecastMSE":float(scores.mean()),"terminalBrier":float(game_scores(v,test[1],test[-1]).mean()),
                   "byCohort":{c:float(scores[[i for i,r in enumerate(va) if r["cohort"]==c]].mean()) for c in original["validationCohorts"]}}
    points=agreement(tables,plan)
    stage=all(scored["transition"]["byCohort"][c]<scored[k]["byCohort"][c]
              for c in original["validationCohorts"] for k in ("identity","terminal"))
    stage2=all(v["pointsOutOf37"]["transition"]>=v["pointsOutOf37"]["native"]
               and v["actionGapMSE"]["transition"]<v["actionGapMSE"]["identity"] for v in points.values())
    assert all(sha(ROOT/f)==h for f,h in pins.items())
    save(out/"result.json",dict(validation=scored,archive=points,forecastPass=stage,rankingPass=stage2,
         eligibleForFreshGames=stage and stage2,trainDecisions=len(train[1]),validationDecisions=len(test[1]),
         futureTerminalRows=int(train[3].sum()),archiveChoices=len(refs),resources={"gpu":torch.cuda.get_device_name(),
         "peakAllocatedMiB":torch.cuda.max_memory_allocated()/2**20,"affinity":sorted(os.sched_getaffinity(0))}))


if __name__=="__main__":
    parser=argparse.ArgumentParser();parser.add_argument("--plan",type=Path,required=True)
    run(parser.parse_args().plan)

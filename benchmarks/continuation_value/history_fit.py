"""Fixed two-seed outcome prediction; private-history summary ablation."""
import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import time

import numpy as np
import torch
from torch import nn

from benchmarks.continuation_value.history_data import ROOT, encode, group_weights


def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def save(path,data):
    with Path(path).open('x') as f:json.dump(data,f,indent=2,allow_nan=False);f.write('\n')


class Critic(nn.Module):
    def __init__(self,arm):
        super().__init__();self.arm=arm
        if arm=='calibration':self.head=nn.Linear(30,1)
        else:
            self.board=nn.Sequential(nn.Conv2d(29,16,3,padding=1),nn.ReLU(),
                nn.Conv2d(16,16,3,padding=1),nn.ReLU(),nn.AdaptiveAvgPool2d((4,4)),nn.Flatten(),
                nn.Linear(256,64),nn.ReLU())
            self.head=nn.Sequential(nn.Linear(64+133+30,64),nn.ReLU(),nn.Linear(64,1))
    def forward(self,board,action,numeric):
        if self.arm=='calibration':return self.head(numeric).squeeze(-1)
        return self.head(torch.cat((self.board(board),action,numeric),dim=1)).squeeze(-1)


def arrays(rows,arm):
    triples=[encode(r['features'],arm=='history') for r in rows]
    return [torch.from_numpy(np.stack([x[i] for x in triples])) for i in range(3)]


def predictions(model,data):
    model.eval()
    with torch.no_grad():return torch.cat([model(*(x[i:i+128] for x in data)).sigmoid()
                                        for i in range(0,len(data[0]),128)]).numpy()


def per_group(rows,terms):
    games=defaultdict(list);group={}
    for r,t in zip(rows,terms):games[r['game']].append(float(t));group[r['game']]=r['group']
    g=defaultdict(list)
    for game,ts in games.items():g[group[game]].append(float(np.mean(ts)))
    return {k:float(np.mean(v)) for k,v in g.items()}


def weighted_brier(rows,p):return float(np.mean(list(per_group(rows,(p-np.array([r['label'] for r in rows]))**2).values())))


def train(plan,arm,seed,output):
    torch.set_num_threads(1);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True)
    torch.manual_seed(seed);rng=np.random.default_rng(seed)
    data=ROOT/plan['output']/'data'
    train=json.loads((data/'train.json').read_text());valid=json.loads((data/'validation.json').read_text())
    assert {r['group'] for r in train}.isdisjoint({r['group'] for r in valid})
    x=arrays(train,arm);vx=arrays(valid,arm)
    y=torch.tensor([r['label'] for r in train],dtype=torch.float32)
    w=torch.tensor(group_weights(train),dtype=torch.float32)
    model=Critic(arm);opt=torch.optim.AdamW(model.parameters(),lr=.02 if arm=='calibration' else .001,weight_decay=.01)
    criterion=nn.BCEWithLogitsLoss(reduction='none');epochs=[];began=time.monotonic()
    for epoch in range(1,plan['epochs']+1):
        model.train();order=rng.permutation(len(train))
        for start in range(0,len(order),128):
            ix=order[start:start+128];opt.zero_grad(set_to_none=True)
            loss=(criterion(model(*(v[ix] for v in x)),y[ix])*w[ix]).mean()
            assert torch.isfinite(loss);loss.backward()
            norm=nn.utils.clip_grad_norm_(model.parameters(),1.);assert torch.isfinite(norm);opt.step()
        probs=predictions(model,vx);brier=weighted_brier(valid,probs)
        checkpoint=output/f'epoch-{epoch:02d}.pt'
        with checkpoint.open('xb') as f:torch.save(dict(arm=arm,seed=seed,epoch=epoch,state=model.state_dict()),f)
        epochs.append(dict(epoch=epoch,validationBrier=brier,checkpoint=str(checkpoint),sha256=sha(checkpoint)))
    selected=min(epochs,key=lambda x:(x['validationBrier'],x['epoch']))
    result=dict(passed=True,arm=arm,seed=seed,epochs=epochs,selected=selected,
        trainRows=len(train),validationRows=len(valid),trainGroups=len({r['group'] for r in train}),
        validationGroups=len({r['group'] for r in valid}),parameters=sum(p.numel() for p in model.parameters()),
        openedDataFiles={str(data/n):sha(data/n) for n in ('train.json','validation.json')},
        seconds=time.monotonic()-began,testPredictions=0)
    save(output/'result.json',result);return result


def evaluate(plan,output):
    torch.set_num_threads(1);torch.set_num_interop_threads(1)
    rows=json.loads((output/'data/test.json').read_text());groups=sorted({r['group'] for r in rows})
    assert len(groups)>=10
    models={};bs={};all_predictions={};latencies={}
    y=np.array([r['label'] for r in rows])
    for seed in plan['seeds']:
        for arm in ('calibration','observation','history'):
            result=json.loads((output/f'{arm}-{seed}/result.json').read_text());sel=result['selected']
            assert sha(sel['checkpoint'])==sel['sha256']
            state=torch.load(sel['checkpoint'],map_location='cpu',weights_only=True)
            model=Critic(arm);model.load_state_dict(state['state']);model.eval();x=arrays(rows,arm)
            p=predictions(model,x);assert np.isfinite(p).all() and ((p>0)&(p<1)).all()
            key=f'{arm}-{seed}';all_predictions[key]=p.tolist();bs[key]=per_group(rows,(p-y)**2)
            if arm=='history':
                sample=[v[:32] for v in x]
                with torch.no_grad():
                    for _ in range(20):model(*sample)
                    elapsed=[]
                    for _ in range(200):
                        t=time.perf_counter();model(*sample);elapsed.append((time.perf_counter()-t)*1000)
                latencies[key]=dict(batch=32,p95Milliseconds=float(np.percentile(elapsed,95)),samples=elapsed)
    rng=np.random.default_rng(plan['bootstrapSeed']);indices=rng.integers(0,len(groups),(10000,len(groups)))
    comparisons=[];passed=True
    for seed in plan['seeds']:
        h=np.array([bs[f'history-{seed}'][g] for g in groups])
        for arm in ('calibration','observation'):
            b=np.array([bs[f'{arm}-{seed}'][g] for g in groups]);gain=b-h
            relative=float(gain.mean()/b.mean());lower=float(np.percentile(gain[indices].mean(1),2.5))
            subgroups=[]
            for field in ('ownPolicy','opponentPolicy','side'):
                for value in sorted({r['features'][field] for r in rows}):
                    mask=np.array([r['features'][field]==value for r in rows]);sub=[r for r,m in zip(rows,mask) if m]
                    hp=np.array(all_predictions[f'history-{seed}'])[mask];bp=np.array(all_predictions[f'{arm}-{seed}'])[mask]
                    delta=weighted_brier(sub,hp)-weighted_brier(sub,bp)
                    subgroups.append(dict(field=field,value=value,brierRegression=delta))
            ok=relative>=.05 and lower>0 and all(x['brierRegression']<=.02 for x in subgroups)
            passed &=ok
            comparisons.append(dict(seed=seed,comparator=arm,relativeBrierGain=relative,
                                    paired95LowerGain=lower,passed=bool(ok),subgroups=subgroups))
    latency=all(v['p95Milliseconds']<=20 for v in latencies.values())
    save(output/'predictions.json',dict(ids=[r['id'] for r in rows],predictions=all_predictions,
        groups=groups,checkpoints={f'{a}-{s}':json.loads((output/f'{a}-{s}/result.json').read_text())['selected']
                                  for a in ('calibration','observation','history') for s in plan['seeds']}))
    save(output/'evaluation.json',dict(predictionPassed=bool(passed),latencyPassed=latency,
        groupBrier=bs,comparisons=comparisons,latencies=latencies,
        gatesPassed=bool(passed and latency),strengthEvidence=False,automaticGames=False))


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--arm',choices=['calibration','observation','history']);p.add_argument('--seed',type=int)
    p.add_argument('--output',type=Path,required=True);p.add_argument('--evaluate',action='store_true');a=p.parse_args()
    plan=json.loads(a.plan.read_text())
    if a.evaluate:evaluate(plan,a.output)
    else:
        assert a.seed in plan['seeds'];train(plan,a.arm,a.seed,a.output)


if __name__=='__main__':main()

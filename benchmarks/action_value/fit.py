"""Fixed fits only; test is opened after all validation choices are sealed."""
import argparse
import json
import os
from pathlib import Path
import sys
import time
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
import numpy as np
import torch
from torch import nn
from benchmarks.action_value.model import arrays,ActionValue
from benchmarks.action_value.metrics import weights,mean_bounds,score,compare,policy_score
from benchmarks.public_policy.learning_data import read,save,sha

ARMS=('calibration','representation')

def setup():
    torch.set_num_threads(1);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True)
    torch.backends.cudnn.benchmark=False;torch.backends.cuda.matmul.allow_tf32=False;torch.backends.cudnn.allow_tf32=False

def predict(model,x,device):
    model.eval();parts=[]
    with torch.no_grad():
        for start in range(0,len(x[0]),64):parts.append(model(*(v[start:start+64].to(device) for v in x)).sigmoid().cpu())
    return torch.cat(parts).numpy()

def teacher(plan):
    item=plan['learning']['teacher'];assert sha(ROOT/item['checkpoint'])==item['sha256']
    result=torch.load(ROOT/item['checkpoint'],map_location='cpu',weights_only=True)
    assert result['arm']=='current' and result['seed']==95110001 and result['epoch']==36
    return result['state']

def train(plan,arm,seed,out,device):
    setup();torch.manual_seed(seed);rng=np.random.default_rng(seed);started=time.monotonic()
    spec=plan['learning'];assert arm in ARMS and seed in spec['seeds']
    if device=='cuda':
        assert torch.cuda.is_available() and torch.cuda.device_count()==1
        torch.cuda.set_per_process_memory_fraction(min(.9,8*1024**3/torch.cuda.get_device_properties(0).total_memory))
    data=ROOT/plan['output']/'data';train_rows=read(data/'train.json');valid_rows=read(data/'validation.json')
    x=arrays([r['features'] for r in train_rows]);vx=arrays([r['features'] for r in valid_rows])
    w=torch.tensor(weights(train_rows),dtype=torch.float32)
    bounds=torch.tensor([[mean_bounds(y) for y in r['outcomes']] for r in train_rows],dtype=torch.float32)
    teacher_state=teacher(plan);model=ActionValue(arm,teacher_state).to(device)
    optimizer=torch.optim.AdamW([p for p in model.parameters() if p.requires_grad],lr=spec['learningRate'],weight_decay=spec['weightDecay'])
    epochs=[];all_predictions=[]
    for epoch in range(1,spec['epochs']+1):
        model.train();order=rng.permutation(len(train_rows))
        for start in range(0,len(order),spec['batchParents']):
            ix=order[start:start+spec['batchParents']];optimizer.zero_grad(set_to_none=True)
            logits=model(*(v[ix].to(device) for v in x));b=bounds[ix].to(device)
            target=logits.detach().sigmoid().clamp(min=b[:,:,0],max=b[:,:,1])
            loss=(nn.functional.binary_cross_entropy_with_logits(logits,target,reduction='none').mean(-1)*w[ix].to(device)).mean()
            assert torch.isfinite(loss);loss.backward()
            assert torch.isfinite(nn.utils.clip_grad_norm_([p for p in model.parameters() if p.requires_grad],spec['gradientCap']))
            optimizer.step()
        if arm=='representation':assert all(torch.equal(v.cpu(),teacher_state[k]) for k,v in model.teacher.state_dict().items())
        prediction=predict(model,vx,device);metric=score(valid_rows,prediction);all_predictions.append(prediction)
        path=out/f'epoch-{epoch:03d}.pt'
        with path.open('xb') as f:torch.save(dict(arm=arm,seed=seed,epoch=epoch,state={k:v.detach().cpu() for k,v in model.state_dict().items()}),f)
        epochs.append(dict(epoch=epoch,validation=metric,checkpoint=str(path.relative_to(ROOT)),sha256=sha(path)))
    with (out/'validation-probabilities.npz').open('xb') as f:np.savez_compressed(f,predictions=np.stack(all_predictions))
    chosen=min(epochs,key=lambda e:(e['validation']['brierUpper'],e['epoch']))
    save(out/'result.json',dict(arm=arm,seed=seed,epochs=epochs,selected=chosen,seconds=time.monotonic()-started,
        teacherFrozen=True,testPredictions=0,device=device,openedDataFiles={str((data/n).relative_to(ROOT)):sha(data/n) for n in ('train.json','validation.json')},
        environment=dict(python=sys.version,torch=torch.__version__,numpy=np.__version__,
            cpus=sorted(os.sched_getaffinity(0)) if hasattr(os,'sched_getaffinity') else None,
            cpuCount=os.cpu_count(),visibleDevices=os.environ.get('CUDA_VISIBLE_DEVICES'))))

def latency(model,rows):
    chosen=sorted(rows,key=lambda r:(-len(r['features']['private']['legal']),r['index']))[:32];assert len(chosen)==32
    with torch.no_grad():
        for r in chosen:model(*arrays([r['features']]))
        single=[]
        for _ in range(10):
            for r in chosen:
                start=time.perf_counter();p=model(*arrays([r['features']])).sigmoid();single.append((time.perf_counter()-start)*1000)
                assert torch.isfinite(p).all()
        batch=[]
        for _ in range(100):
            start=time.perf_counter();p=model(*arrays([r['features'] for r in chosen])).sigmoid();batch.append((time.perf_counter()-start)*1000)
            assert torch.isfinite(p).all()
    return dict(parentIds=[r['index'] for r in chosen],singleMilliseconds=single,batch32Milliseconds=batch,
                singleP95=float(np.percentile(single,95)),batch32P95=float(np.percentile(batch,95)))

def evaluate(plan,out):
    setup();spec=plan['learning'];selected={}
    # No test data is opened until every fit's validation selection is saved.
    for arm in ARMS:
        for seed in spec['seeds']:
            key=f'{arm}-{seed}';fit=read(out/key/'result.json')
            chosen=min(fit['epochs'],key=lambda e:(e['validation']['brierUpper'],e['epoch']))
            assert chosen==fit['selected'] and sha(ROOT/chosen['checkpoint'])==chosen['sha256'];selected[key]=chosen
    save(out/'selected-before-test.json',selected)
    rows=read(out/'data/test.json');x=arrays([r['features'] for r in rows]);predictions={};metrics={};timings={}
    teacher_state=teacher(plan)
    for arm in ARMS:
        for seed in spec['seeds']:
            key=f'{arm}-{seed}';chosen=selected[key];checkpoint=torch.load(ROOT/chosen['checkpoint'],map_location='cpu',weights_only=True)
            assert (checkpoint['arm'],checkpoint['seed'],checkpoint['epoch'])==(arm,seed,chosen['epoch'])
            model=ActionValue(arm,teacher_state);model.load_state_dict(checkpoint['state']);model.eval()
            if arm=='representation':assert all(torch.equal(v,teacher_state[k]) for k,v in model.teacher.state_dict().items())
            p=predict(model,x,'cpu');predictions[key]=p;metrics[key]=score(rows,p)
            if arm=='representation':timings[key]=latency(model,rows)
    with (out/'test-probabilities.npz').open('xb') as f:np.savez_compressed(f,**predictions)
    save(out/'test-parent-ids.json',[r['index'] for r in rows])
    comparisons={str(seed):compare(rows,predictions[f'representation-{seed}'],predictions[f'calibration-{seed}'],spec['bootstrapSeed']) for seed in spec['seeds']}
    fast=all(v['singleP95']<=spec['latencySingleP95Milliseconds'] and v['batch32P95']<=spec['latencyBatch32P95Milliseconds'] for v in timings.values())
    raw=dict(original=policy_score(rows,[0]*len(rows)),historicalValue=policy_score(rows,
        [int(r['features']['search'][1][0]>r['features']['search'][0][0]) for r in rows]))
    save(out/'evaluation.json',dict(passed=all(v['passed'] for v in comparisons.values()) and fast,comparisons=comparisons,
        metrics=metrics,rawPolicies=raw,latencies=timings,latencyPassed=fast,automaticGames=False,strengthEvidence=False))

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--plan',type=Path,required=True);ap.add_argument('--output',type=Path,required=True)
    ap.add_argument('--arm',choices=ARMS);ap.add_argument('--seed',type=int);ap.add_argument('--device',choices=('cpu','cuda'),default='cpu')
    ap.add_argument('--evaluate',action='store_true');a=ap.parse_args();plan=read(a.plan)
    if a.evaluate:evaluate(plan,a.output)
    else:train(plan,a.arm,a.seed,a.output,a.device)

if __name__=='__main__':main()

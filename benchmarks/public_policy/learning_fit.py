"""Fixed public-policy fits; test inference follows all validation selections."""
import argparse
import json
import os
from pathlib import Path
import resource
import sys
import time

ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
import numpy as np
import torch
from torch import nn
from benchmarks.public_policy.learning_data import ARMS,arrays,identifier,read,save,sha,weights,mean
from benchmarks.public_policy.learning_model import Policy
from benchmarks.public_policy.learning_metrics import score,compare


def setup():
    torch.set_num_threads(1);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True)
    torch.backends.cudnn.benchmark=False;torch.backends.cuda.matmul.allow_tf32=False;torch.backends.cudnn.allow_tf32=False


def predict(model, inputs, device):
    model.eval();output=[]
    with torch.no_grad():
        for start in range(0,len(inputs[0]),256):
            output.append(model(*(x[start:start+256].to(device) for x in inputs)).cpu())
    return torch.cat(output).numpy()


def train(plan, arm, seed, output, device):
    setup();torch.manual_seed(seed);rng=np.random.default_rng(seed);began=time.monotonic()
    if device=='cuda':
        assert torch.cuda.is_available() and torch.cuda.device_count()==1
        total=torch.cuda.get_device_properties(0).total_memory
        torch.cuda.set_per_process_memory_fraction(min(.9,16*1024**3/total),0)
    data=ROOT/plan['output']/'data';train=read(data/'train.json');valid=read(data/'validation.json')
    x=arrays(train);vx=arrays(valid);w=torch.tensor(weights(train),dtype=torch.float32)
    y=torch.tensor([r['features']['legal'].index(r['target']) for r in train],dtype=torch.long)
    model=Policy(arm).to(device);optimizer=torch.optim.AdamW(model.parameters(),lr=.001,weight_decay=.01)
    epochs=[];valid_target=[]
    for epoch in range(1,41):
        model.train();order=rng.permutation(len(train))
        for start in range(0,len(order),256):
            ix=order[start:start+256];optimizer.zero_grad(set_to_none=True)
            probabilities=model(*(v[ix].to(device) for v in x))
            selected=probabilities.gather(1,y[ix].to(device)[:,None]).squeeze(1)
            loss=(-selected.log()*w[ix].to(device)).mean();assert torch.isfinite(loss)
            loss.backward();assert torch.isfinite(nn.utils.clip_grad_norm_(model.parameters(),1.));optimizer.step()
        p=predict(model,vx,device);metric=score(valid,p)
        valid_target.append([float(p[i,r['features']['legal'].index(r['target'])]) for i,r in enumerate(valid)])
        path=output/f'epoch-{epoch:02d}.pt'
        with path.open('xb') as f:torch.save(dict(arm=arm,seed=seed,epoch=epoch,state={k:v.detach().cpu() for k,v in model.state_dict().items()}),f)
        epochs.append(dict(epoch=epoch,validationNll=metric['nll'],top1=metric['top1'],top3=metric['top3'],
                           checkpoint=str(path.relative_to(ROOT)),sha256=sha(path)))
        assert resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*1024 <= 16*1024**3
    save(output/'validation-target-probabilities.json',dict(ids=[identifier(r) for r in valid],probabilities=valid_target))
    save(output/'result.json',dict(arm=arm,seed=seed,epochs=epochs,
        selected=min(epochs,key=lambda e:(e['validationNll'],e['epoch'])),parameters=sum(p.numel() for p in model.parameters()),
        seconds=time.monotonic()-began,device=device,gpuPeakBytes=torch.cuda.max_memory_allocated() if device=='cuda' else 0,
        maximumRssBytes=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*1024,
        openedDataFiles={str((data/n).relative_to(ROOT)):sha(data/n) for n in ('train.json','validation.json')},
        testPredictions=0,environment=dict(python=sys.version,torch=torch.__version__,numpy=np.__version__,
        visibleDevices=os.environ.get('CUDA_VISIBLE_DEVICES'),cpus=sorted(os.sched_getaffinity(0)))))


def latency(model, rows):
    chosen=sorted(rows,key=lambda r:(-len(r['features']['legal']),identifier(r)))[:32]
    def single(row):return model(*arrays([row]))
    with torch.no_grad():
        for row in chosen:single(row)
        samples=[]
        for _ in range(10):
            for row in chosen:
                start=time.perf_counter();p=single(row);samples.append((time.perf_counter()-start)*1000)
                assert torch.isfinite(p).all()
        for _ in range(10):model(*arrays(chosen))
        batches=[]
        for _ in range(100):
            start=time.perf_counter();p=model(*arrays(chosen));batches.append((time.perf_counter()-start)*1000)
            assert torch.isfinite(p).all()
    return dict(ids=[identifier(r) for r in chosen],singleMilliseconds=samples,batch32Milliseconds=batches,
                singleP95=float(np.percentile(samples,95)),batch32P95=float(np.percentile(batches,95)))


def evaluate(plan, output):
    setup();selected={}
    for arm in ARMS:
        for seed in plan['seeds']:
            key=f'{arm}-{seed}';fit=read(output/key/'result.json')
            selected[key]=min(fit['epochs'],key=lambda e:(e['validationNll'],e['epoch']))
            assert selected[key]==fit['selected'] and sha(ROOT/selected[key]['checkpoint'])==selected[key]['sha256']
    gains=[1-selected[f'memory-{s}']['validationNll']/selected[f'current-{s}']['validationNll'] for s in plan['seeds']]
    locked='memory' if min(gains)>=.05 else 'current'
    save(output/'selected-before-test.json',dict(checkpoints=selected,lockedArm=locked,memoryValidationGains=gains))
    rows=read(output/'data/test.json');inputs=arrays(rows);predictions={};metrics={};times={}
    for arm in ARMS:
        for seed in plan['seeds']:
            key=f'{arm}-{seed}';checkpoint=selected[key]
            state=torch.load(ROOT/checkpoint['checkpoint'],map_location='cpu',weights_only=True)
            assert (state['arm'],state['seed'],state['epoch'])==(arm,seed,checkpoint['epoch'])
            model=Policy(arm);model.load_state_dict(state['state']);model.eval()
            probabilities=predict(model,inputs,'cpu');predictions[key]=probabilities;metrics[key]=score(rows,probabilities)
            if arm==locked:times[key]=latency(model,rows)
    with (output/'test-probabilities.npz').open('xb') as f:np.savez_compressed(f,**predictions)
    save(output/'test-ids.json',[identifier(r) for r in rows])
    comparisons={f'{arm}-{s}':compare(rows,predictions[f'{arm}-{s}'],predictions[f'linear-{s}'],plan['bootstrapSeed'])
                 for arm in ('current','memory') for s in plan['seeds']}
    predictive=all(comparisons[f'{locked}-{s}']['passed'] for s in plan['seeds'])
    fast=all(v['singleP95']<=10 and v['batch32P95']<=50 for v in times.values())
    save(output/'evaluation.json',dict(lockedArm=locked,metrics=metrics,comparisons=comparisons,latencies=times,
        predictionPassed=predictive,latencyPassed=fast,gatesPassed=predictive and fast,
        testProbabilitiesSha256=sha(output/'test-probabilities.npz'),strengthEvidence=False,automaticGames=False))


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--arm',choices=ARMS);p.add_argument('--seed',type=int);p.add_argument('--device',default='cpu',choices=('cpu','cuda'))
    p.add_argument('--evaluate',action='store_true');a=p.parse_args();plan=read(a.plan)
    if a.evaluate:evaluate(plan,a.output)
    else:assert a.seed in plan['seeds'];train(plan,a.arm,a.seed,a.output,a.device)


if __name__=='__main__':main()

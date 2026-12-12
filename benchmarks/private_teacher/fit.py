"""Private recurrent teacher distillation; requires a separate frozen fit plan.

Only final eligible teacher actions are policy targets. Full-game teacher
returns initialize the value head, but are not student-policy rollout values.
Test families are inaccessible to this fitting entry point.
"""
import argparse
import json
import math
import os
from pathlib import Path
import sys
import time
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
import numpy as np
import torch
from benchmarks.belief_value.data import sha
from research.selfplay.model import Policy
from research.selfplay.private import PrivateStream,pad_actions
from research.selfplay.sequence_batched import sequence_batched


def read(path):return json.loads(path.read_text())
def write(path,value):
    with path.open('x') as f:json.dump(value,f,indent=2,allow_nan=False);f.write('\n')


def stream(private,result):
    assert set(private)=={'side','observations','ownMoves','decisions'}
    side=private['side']=='white';s=PrivateStream(side);features=[];decisions=[];times=[];labels=[]
    for ply,text in enumerate(private['observations']):
        event=s.observe(text);features.append(event.features)
        if not event.own_turn:continue
        record=private['decisions'][str(ply)];move=private['ownMoves'][str(ply)]
        assert list(event.moves)==record['legal'] and record['move']==move
        if record['targetEligible']:
            assert record['teacher'] and record['source'] in ('book','search','search_checkpoint')
            times.append(ply);decisions.append(event);labels.append(event.moves.index(move))
        s.record_move(move)
    if not decisions:return None
    actions,mask=pad_actions(decisions)
    value=None if result=='*' else {'1-0':1.,'0-1':-1.,'1/2-1/2':0.}[result]*(1 if side else -1)
    return dict(features=np.stack(features),times=np.array(times,dtype=np.int64),actions=actions,mask=mask,
                labels=np.array(labels,dtype=np.int64),value=value)


def load_split(collection,split):
    assert split in ('train','validation'),'Fitting must not open the test split'
    plan=read(collection/'protocol.json');rows=[];files={}
    import hashlib
    for spec in plan['games']:
        if spec['split']!=split:continue
        folder=collection/f"game-{spec['index']:04d}"
        result=read(folder/'result.json');assert result['spec']==spec and result['audit']['passed']
        for side in ('white','black'):
            path=folder/(side+'-private.json');raw=path.read_bytes()
            digest=hashlib.sha256(raw).hexdigest();assert digest==result['files'][path.name]
            files[str(path.relative_to(ROOT))]=digest
            row=stream(json.loads(raw),result['result'])
            if row is not None:rows.append(row|dict(family=spec['family'],side=side))
    assert rows
    return rows,files


def batch(rows,device):
    length=max(len(r['features']) for r in rows);width=max(r['actions'].shape[1] for r in rows)
    features=np.zeros((length,len(rows),23,8,8),dtype=np.float32)
    n=sum(len(r['labels']) for r in rows)
    actions=np.zeros((n,width,3),dtype=np.int64);mask=np.zeros((n,width),dtype=np.bool_)
    ts=[];bs=[];ys=[];values=[];value_mask=[];cursor=0
    for i,row in enumerate(rows):
        features[:len(row['features']),i]=row['features'];count=len(row['labels']);w=row['actions'].shape[1]
        actions[cursor:cursor+count,:w]=row['actions'];mask[cursor:cursor+count,:w]=row['mask'];cursor+=count
        ts.extend(row['times']);bs.extend([i]*count);ys.extend(row['labels'])
        values.extend([row['value'] if row['value'] is not None else 0.]*count)
        value_mask.extend([row['value'] is not None]*count)
    tensor=lambda x,dtype=None:torch.as_tensor(x,dtype=dtype,device=device)
    return dict(features=tensor(features),times=tensor(ts,torch.long),streams=tensor(bs,torch.long),
                actions=tensor(actions),mask=tensor(mask),labels=tensor(ys,torch.long),
                values=tensor(values,torch.float32),valueMask=tensor(value_mask,torch.bool))


def predict(model,b):
    hidden,spatial=sequence_batched(model,b['features'])
    return model.decision(hidden[b['times'],b['streams']],spatial[b['times'],b['streams']],b['actions'],b['mask'])


def evaluate(model,rows,device,batch_size):
    model.eval();count=correct=top3=late_count=late_top3=0;nll=uniform=0.
    with torch.no_grad():
        for start in range(0,len(rows),batch_size):
            b=batch(rows[start:start+batch_size],device);logits,_=predict(model,b)
            logp=logits.log_softmax(-1);y=b['labels'];loss=-logp.gather(1,y[:,None]).squeeze(1)
            three=(logits.topk(min(3,logits.shape[1]),dim=1).indices==y[:,None]).any(1)
            count+=len(y);correct+=int((logits.argmax(-1)==y).sum());top3+=int(three.sum());nll+=float(loss.sum())
            uniform+=float(b['mask'].sum(1).float().log().sum());late=b['times']>=24
            late_count+=int(late.sum());late_top3+=int((three&late).sum())
    return dict(decisions=count,nll=nll/count,uniformNll=uniform/count,top1=correct/count,top3=top3/count,
                postOpeningDecisions=late_count,postOpeningTop3=late_top3/late_count if late_count else None)


def train(plan,seed,out):
    assert plan['status']=='registered' and plan['kind']=='private-teacher-fit' and seed in plan['trainingSeeds']
    torch.set_num_threads(1);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True)
    torch.backends.cudnn.benchmark=False;torch.backends.cuda.matmul.allow_tf32=False;torch.backends.cudnn.allow_tf32=False
    torch.manual_seed(seed);rng=np.random.default_rng(seed);device='cuda';assert torch.cuda.is_available()
    assert torch.cuda.device_count()==1
    torch.cuda.set_per_process_memory_fraction(min(.9,24*1024**3/torch.cuda.get_device_properties(0).total_memory))
    collection=ROOT/plan['collection'];review=read(ROOT/plan['collectionReview'])
    assert review['passed'] and not review['qualificationOnly'] and review['collectionGames']==512
    assert read(collection/'collection.json')['dataGate']
    train_rows,train_files=load_split(collection,'train');validation,valid_files=load_split(collection,'validation')
    assert not {r['family'] for r in train_rows}&{r['family'] for r in validation}
    model=Policy(memory_size=plan['memorySize']).to(device)
    optimizer=torch.optim.AdamW(model.parameters(),lr=plan['learningRate'],weight_decay=plan['weightDecay'])
    began=time.monotonic();epochs=[];out.mkdir(exist_ok=False)
    write(out/'inputs.json',dict(train=train_files,validation=valid_files,testOpened=False))
    write(out/'environment.json',dict(python=sys.version,torch=torch.__version__,numpy=np.__version__,
        gpu=torch.cuda.get_device_name(0),visibleDevices=os.environ.get('CUDA_VISIBLE_DEVICES'),
        cpuAffinity=sorted(os.sched_getaffinity(0)),threads=torch.get_num_threads(),
        trainingStreams=len(train_rows),validationStreams=len(validation)))
    for epoch in range(1,plan['epochs']+1):
        model.train();order=rng.permutation(len(train_rows));losses=[]
        for start in range(0,len(order),plan['batchStreams']):
            b=batch([train_rows[i] for i in order[start:start+plan['batchStreams']]],device)
            logits,value=predict(model,b)
            policy_loss=torch.nn.functional.cross_entropy(logits,b['labels'])
            valid=b['valueMask'];value_loss=(value[valid]-b['values'][valid]).square().mean() if valid.any() else value.sum()*0
            loss=policy_loss+plan['valueWeight']*value_loss;assert torch.isfinite(loss)
            optimizer.zero_grad(set_to_none=True);loss.backward()
            assert torch.isfinite(torch.nn.utils.clip_grad_norm_(model.parameters(),1.));optimizer.step();losses.append(float(loss.detach()))
        metrics=evaluate(model,validation,device,plan['batchStreams'])
        checkpoint=out/f'epoch-{epoch:03d}.pt'
        with checkpoint.open('xb') as f:torch.save(dict(state={k:v.detach().cpu() for k,v in model.state_dict().items()},
                memorySize=plan['memorySize'],seed=seed,epoch=epoch,kind='private-teacher-distillation',
                valueSemantics='teacher-outcome initialization, not student continuation values'),f)
        digest=sha(checkpoint)
        row=dict(epoch=epoch,validation=metrics,trainLoss=float(np.mean(losses)),checkpoint=str(checkpoint.relative_to(ROOT)),sha256=digest)
        epochs.append(row);write(out/f'epoch-{epoch:03d}.json',row)
    selected=min(epochs,key=lambda r:(r['validation']['nll'],r['epoch']))
    write(out/'result.json',dict(seed=seed,epochs=epochs,selected=selected,testOpened=False,seconds=time.monotonic()-began,
        gpuPeakBytes=torch.cuda.max_memory_allocated(),parameters=sum(p.numel() for p in model.parameters())))


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);p.add_argument('--seed',type=int,required=True)
    p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    # Parent fit scheduler must own the compute/source locks, exactly as the
    # other GPU fitting workers. This module is not launched by the data study.
    train(read(a.plan),a.seed,a.output)


if __name__=='__main__':main()

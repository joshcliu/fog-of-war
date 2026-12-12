"""Matched additive/spatial fits and independently executed cold CPU costs."""
from collections import Counter
from pathlib import Path
import math,os,random,time
import numpy as np
import torch
from benchmarks.history_particles.study import read,save,sha
from benchmarks.history_particles.review import FowBoard,position_key
from benchmarks.history_particles.surrogate_data import private_query
from research.history_particles import Query
from research.history_bridge import BridgePotential
from research.history_bridge_surrogate import context,hypothesis,LOG_FLOOR
from research.history_spatial_surrogate import make_model,make_potential


def load_split(root,collection,split,device):
    contexts=[];boards=[];meta=[];indices=[];labels=[];groups=[];offset=0
    for game_index,item in enumerate(collection):
        if item['game']['split']!=split:continue
        path=root/item['output']/'arrays.npz';assert sha(path)==item['arraysSha256']
        with np.load(path,allow_pickle=False) as data:
            contexts.append(data['contexts']);boards.append(data['boards']);meta.append(data['metadata'])
            indices.append(data['indices']+offset);labels.append(data['labels']);groups.extend([game_index]*len(data['labels']))
            offset+=len(data['contexts'])
    return dict(ctx=torch.tensor(np.concatenate(contexts),device=device,dtype=torch.float32),
        board=torch.tensor(np.concatenate(boards),device=device,dtype=torch.int64),
        meta=torch.tensor(np.concatenate(meta),device=device),indices=torch.tensor(np.concatenate(indices),device=device,dtype=torch.int64),
        labels=torch.tensor(np.concatenate(labels),device=device),groups=np.array(groups))


def predict(model,data,batch=1024):
    values=[]
    with torch.inference_mode():
        for start in range(0,len(data['labels']),batch):
            sl=slice(start,start+batch)
            values.append(model(data['ctx'][data['indices'][sl]],data['board'][sl],data['meta'][sl]).cpu().numpy())
    return np.concatenate(values)


def scores(labels,prediction,groups,constant):
    result={}
    for name,mask in [('all',np.ones(len(labels),dtype=bool)),('zero',labels<LOG_FLOOR+1e-5),('positive',labels>=LOG_FLOOR+1e-5)]:
        assert mask.any()
        per=[];base=[];mae=[]
        for g in np.unique(groups):
            selected=mask&(groups==g)
            if not selected.any():continue
            per.append(float(np.mean((prediction[selected]-labels[selected])**2)))
            base.append(float(np.mean((constant-labels[selected])**2)))
            mae.append(float(np.mean(abs(prediction[selected]-labels[selected]))))
        result[name]=dict(rows=int(mask.sum()),families=len(per),mse=float(np.mean(per)),constantMse=float(np.mean(base)),mae=float(np.mean(mae)))
    return result


def fit(job):
    root=Path(job['root']);out=root/job['output'];out.mkdir(exist_ok=False)
    os.sched_setaffinity(0,{job['cpu']});torch.set_num_threads(1);torch.set_num_interop_threads(1)
    torch.manual_seed(job['seed']);np.random.seed(job['seed']%(2**32));random.seed(job['seed'])
    torch.use_deterministic_algorithms(True);torch.backends.cudnn.benchmark=False
    torch.backends.cuda.matmul.allow_tf32=False;torch.backends.cudnn.allow_tf32=False
    device=torch.device('cuda:'+str(job['gpu']));torch.cuda.set_device(device);began=time.monotonic()
    train=load_split(root,job['collection'],'train',device);validation=load_split(root,job['collection'],'validation',device)
    model=make_model(job['kind']).to(device);optimizer=torch.optim.AdamW(model.parameters(),lr=1e-3,weight_decay=1e-4)
    constant=float(train['labels'].mean());best=math.inf;best_epoch=None;training_log=[]
    for epoch in range(1,job['epochs']+1):
        model.train();order=torch.randperm(len(train['labels']),device=device);loss_total=0.
        for start in range(0,len(order),512):
            ids=order[start:start+512]
            pred=model(train['ctx'][train['indices'][ids]],train['board'][ids],train['meta'][ids])
            loss=(pred-train['labels'][ids]).square().mean();optimizer.zero_grad(set_to_none=True);loss.backward();optimizer.step()
            assert torch.isfinite(loss);loss_total+=float(loss.detach())*len(ids)
        model.eval();values=predict(model,validation)
        labels=validation['labels'].cpu().numpy();report=scores(labels,values,validation['groups'],constant)
        metric=report['all']['mse'];row=dict(epoch=epoch,trainMse=loss_total/len(order),validation=report)
        save(out/f'epoch-{epoch:02d}.json',row);training_log.append(row)
        if metric<best:
            best=metric;best_epoch=epoch
            torch.save(dict(schema='spatial-comparison-v1',kind=job['kind'],seed=job['seed'],epoch=epoch,constant=constant,
                state={k:v.detach().cpu().clone() for k,v in model.state_dict().items()}),out/f'epoch-{epoch:02d}.pt')
    checkpoint=out/f'epoch-{best_epoch:02d}.pt'
    payload=torch.load(checkpoint,map_location=device,weights_only=True);model.load_state_dict(payload['state']);model.eval()
    test=load_split(root,job['collection'],'test',device);values=predict(model,test);labels=test['labels'].cpu().numpy()
    np.savez_compressed(out/'test-predictions.npz',predictions=values,labels=labels,groups=test['groups'])
    report=scores(labels,values,test['groups'],constant)
    checks=dict(allMse25PercentBetter=report['all']['mse']<=.75*report['all']['constantMse'],
        logPotentialMaeAtMostHalf=report['all']['mae']<=.5,
        zeroNoRegression=report['zero']['mse']<=report['zero']['constantMse'],
        positiveNoRegression=report['positive']['mse']<=report['positive']['constantMse'])
    result=dict(kind=job['kind'],seed=job['seed'],gpu=job['gpu'],cpu=job['cpu'],checkpoint=str(checkpoint.relative_to(root)),
        checkpointSha256=sha(checkpoint),selectedEpoch=best_epoch,selection='lowest grouped validation MSE;test once',
        epochs=job['epochs'],parameters=sum(p.numel() for p in model.parameters()),trainRows=len(train['labels']),
        validationRows=len(validation['labels']),testRows=len(test['labels']),test=report,checks=checks,
        predictionGate=all(checks.values()),seconds=time.monotonic()-began,torch=torch.__version__,
        gpuName=torch.cuda.get_device_name(device),gpuPeakBytes=torch.cuda.max_memory_allocated(device))
    save(out/'summary.json',result);return result


def benchmark(job):
    """Cold query context + batched CPU heads versus exact teacher, per game."""
    import chess
    root=Path(job['root']);torch.set_num_threads(1)
    item=job['item'];raw=read(root/item['game']['path']);rows=read(root/item['output']/'rows.json');models=[]
    for path in job['checkpoints']:
        p=torch.load(root/path,map_location='cpu',weights_only=True);m=make_model(p['kind']);m.load_state_dict(p['state']);m.eval();models.append(m)
    b=FowBoard();keys=[(position_key(b),)];fens=[b.fen(en_passant='fen',promoted=True)]
    for frame in raw['frames'][1:49]:
        b.push(chess.Move.from_uci(frame['move']));keys.append(keys[-1]+(position_key(b),));fens.append(b.fen(en_passant='fen',promoted=True))
    results=[]
    for side in (True,False):
        query=Query.from_private(private_query(raw,side));selected=[r for r in rows if r['side']==side];groups={}
        states=[]
        for r in selected:
            board=FowBoard(fens[r['basePly']]);chain=keys[r['basePly']]
            board.push(chess.Move.from_uci(r['action']));chain=chain+(position_key(board),)
            if r['ownFollow']:
                board.push(chess.Move.from_uci(dict(query.own_moves)[r['depth']]));chain=chain+(position_key(board),)
            assert board.fen(en_passant='fen',promoted=True)==r['fen']
            groups.setdefault(r['depth'],[]).append((r['fen'],chain,r['depth']))
        start=time.perf_counter();teacher=BridgePotential(query,root/job['library'])
        for group in groups.values():
            for state in group:teacher.value(*state)
        exact_time=time.perf_counter()-start
        for index,model in enumerate(models):
            start=time.perf_counter();surrogate=make_potential(query,model);predicted=[]
            for group in groups.values():predicted.extend(surrogate.values(group))
            seconds=time.perf_counter()-start;parity=0.
            # Independently use the complete Torch forward, without the cached
            # context/NumPy head. This check is outside timed inference.
            for group in groups.values():
                codes=[];meta=[];ctx=[]
                for f,k,d in group:
                    x,z=hypothesis(f,side,d,48,Counter(k)[k[-1]]);codes.append(x);meta.append(z);ctx.append(context(query,d))
                with torch.inference_mode():
                    direct=np.exp(model(torch.from_numpy(np.stack(ctx)),torch.from_numpy(np.stack(codes)),torch.from_numpy(np.stack(meta))).numpy().astype(np.float64))
                fast=np.array(surrogate.values(group));error=float(np.max(abs(direct-fast)));parity=max(parity,error)
                assert error<2e-6
            results.append(dict(side='white' if side else 'black',model=index,rows=sum(len(v) for v in groups.values()),
                exactSeconds=exact_time,surrogateSeconds=seconds,speedup=exact_time/seconds,
                maximumProbabilityDiscrepancy=parity,contextSeconds=surrogate.contextSeconds))
    return dict(game=item['game']['id'],cpu=sorted(os.sched_getaffinity(0)),results=results,passed=True)

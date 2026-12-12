"""Development evaluation only, after every fixed-epoch fit has been sealed."""
import argparse
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
import numpy as np
import torch
from benchmarks.inventory_learning.ordered_data import ARMS,load_games,metric,predict,read,save,sha
from benchmarks.inventory_learning.data import facts_from_private
from benchmarks.joint_belief.evaluate import check_observation,context_indices
from benchmarks.joint_belief.fit import setup
from benchmarks.joint_belief.inventory_review import possible
from research.selfplay.ordered_belief import OrderedBudgetBelief,FORWARD
from research.selfplay.ordered_inventory import OrderedInventory
from research.selfplay.inventory_decoder import InventoryConstraints
from research.selfplay.inventory_feasibility import analyze_placement
from research.selfplay.joint_belief import Constraints,JointBelief


FIELDS=('all','occupied','early','late','occupied_early','occupied_late')


def metric_masks(hidden,target):
    positions=np.flatnonzero(hidden);early=np.zeros(64,dtype=bool)
    early[positions[:len(positions)//2]]=True
    late=hidden & ~early
    return dict(all=hidden,occupied=hidden&(target>0),early=early,late=late,
                occupied_early=early&(target>0),occupied_late=late&(target>0))


@torch.no_grad()
def draw(model,stream,index,arm,seed):
    ply=int(stream['decisions'][index])
    f=torch.tensor(stream['features'][:ply+1],dtype=torch.float32)[:,None]
    h,z=model.sequence(f)
    fact=facts_from_private(stream,stream['side'],[ply])[0]
    current=f[-1].expand(64,-1,-1,-1)
    hidden,spatial=h[-1].expand(64,-1),z[-1].expand(64,-1,-1)
    rng=torch.Generator().manual_seed(seed)
    if arm=='raw':
        c=Constraints.from_private(current,[fact.enemy_total]*64)
        tokens,_=JointBelief.sample(model,hidden,spatial,c,generator=rng)
    elif arm=='forward':
        c=OrderedInventory(current,[fact]*64,FORWARD)
        tokens,_=model.sample(hidden,spatial,c,generator=rng)
    elif arm=='mixture':
        tokens,_,_=model.sample_mixture(hidden,spatial,current,[fact]*64,generator=rng)
    else:raise ValueError('Unknown arm')
    raw=tokens.numpy();check_observation(raw,stream,ply)
    valid=np.asarray([not analyze_placement(r,fact)['reasons'] for r in raw])
    independent=np.asarray([possible(r,fact.captures,stream['side'],ply) for r in raw])
    assert np.array_equal(valid,independent)
    if arm!='raw':assert valid.all()
    return raw.astype(np.int8),valid


@torch.no_grad()
def sampling(model,games,arm,seed):
    rows,arrays,contexts=[],{},[];number=0
    for game in games:
        sides=[]
        for stream in game['streams']:
            examples=[]
            for index in context_indices(stream):
                ply=int(stream['decisions'][index]);draw_seed=seed+number
                tokens,valid=draw(model,stream,index,arm,draw_seed)
                key=str(number);arrays[key]=tokens;number+=1
                target=stream['targets'][index]
                hidden=~stream['features'][ply,12].reshape(64)
                histogram=(tokens[:,:,None]==np.arange(7)[None,None]).sum(0)
                error=((histogram/64-np.eye(7)[target])**2).sum(-1)
                values={k:float(error[m].mean()) if m.any() else None for k,m in metric_masks(hidden,target).items()}
                examples.append(dict(index=index,ply=ply,rawKey=key,seed=draw_seed,values=values,
                    proposalCount=64,invalidInventories=int((~valid).sum()),uniquePlacements=len(np.unique(tokens,axis=0)),
                    currentObservationPassed=True,histogram=histogram.tolist()))
                contexts.append((ply,game['id'],stream['side'],stream,index,draw_seed,key))
            sides.append(dict(side=stream['side'],examples=examples))
        aggregate={}
        for field in FIELDS:
            means=[]
            for side in sides:
                xs=[e['values'][field] for e in side['examples'] if e['values'][field] is not None]
                if xs:means.append(float(np.mean(xs)))
            aggregate[field]=float(np.mean(means)) if means else None
        rows.append(dict(id=game['id'],group=game['group'],values=aggregate,streams=sides))
    return rows,arrays,sorted(contexts,key=lambda x:(-x[0],x[1],x[2]))


def evaluate(plan,arm,seed,output):
    setup();start=time.monotonic();folder=ROOT/plan['output']
    selected=read(folder/'sealed-models.json')[f'{arm}-{seed}']
    assert sha(ROOT/selected['checkpoint'])==selected['sha256']
    checkpoint=torch.load(ROOT/selected['checkpoint'],map_location='cpu',weights_only=True)
    assert (checkpoint['arm'],checkpoint['seed'],checkpoint['epoch'])==(arm,seed,plan['fit']['epochs'])
    model=OrderedBudgetBelief().eval();model.load_state_dict(checkpoint['state'])
    games,opened=load_games(plan,'development')
    predictions=predict(model,games,arm,batch_games=plan['fit']['batchGames'])
    save(output/'development-likelihoods.json',predictions)
    rows,arrays,contexts=sampling(model,games,arm,plan['evaluation']['samplingSeed'])
    save(output/'development-samples.json',rows)
    with (output/'draws.npz').open('xb') as f:np.savez_compressed(f,**arrays)
    contexts=contexts[:plan['evaluation']['latencyContexts']]
    assert len(contexts)==plan['evaluation']['latencyContexts']
    for _,_,_,stream,index,draw_seed,_ in contexts:draw(model,stream,index,arm,draw_seed)
    times=[]
    for repetition in range(plan['evaluation']['latencyRepeats']):
        for ply,game,side,stream,index,draw_seed,key in contexts:
            before=time.perf_counter();actual,_=draw(model,stream,index,arm,draw_seed)
            elapsed=time.perf_counter()-before
            assert np.array_equal(actual,arrays[key])
            times.append(dict(game=game,side=side,ply=ply,repetition=repetition,seconds=elapsed))
    examples=[e for r in rows for s in r['streams'] for e in s['examples']]
    save(output/'result.json',dict(arm=arm,seed=seed,selected=selected,games=len(games),postNll=metric(predictions),
        sampledContexts=len(examples),invalidInventories=sum(e['invalidInventories'] for e in examples),
        drawsSha256=sha(output/'draws.npz'),openedDataFiles=opened,seconds=time.monotonic()-start,
        latency=times,latencyP95Seconds=float(np.percentile([r['seconds'] for r in times],95)),
        latencyIncludes='Full private-prefix encoding,64draws, mixture density when applicable, and independent observation/inventory audit',
        developmentOnly=True,strengthEvidence=False))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--arm',choices=ARMS,required=True);p.add_argument('--seed',type=int,required=True)
    p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    evaluate(read(a.plan),a.arm,a.seed,a.output)

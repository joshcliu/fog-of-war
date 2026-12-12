"""Matched training work for raw, forward-budget and two-order proposals."""
import hashlib
import numpy as np
import torch
from benchmarks.inventory_learning import budget_data as legacy
from benchmarks.inventory_learning.data import facts_from_private
from benchmarks.inventory_learning.learning_data import game_loss,metric,read,save,sha,ROOT
from research.selfplay.ordered_belief import OrderedBudgetBelief,FORWARD,REVERSE
from research.selfplay.ordered_inventory import OrderedInventory

ARMS=('raw','forward','mixture')


def direction(game_id,epoch):
    """Exactly half of an even number of epochs per game, independent of labels."""
    if epoch<1:raise ValueError('Training epochs start at one')
    return (int(hashlib.sha256(game_id.encode()).hexdigest()[:8],16)+epoch)%2


def load_games(plan,split):
    games,opened=legacy.load_games(plan,split)
    for game in games:
        for s in game['streams']:
            f=torch.tensor(s['features'][s['decisions']],dtype=torch.float32)
            c=OrderedInventory(f,facts_from_private(s,s['side']),REVERSE)
            t=torch.tensor(s['targets'],dtype=torch.long)
            s['reverse_masks']=c.masks(t).numpy()
            values=c.budget_teacher(t).numpy();s['reverse_budgets']=values.astype(np.float16)
            assert np.array_equal(s['reverse_budgets'].astype(np.float32),values)
    return games,opened


def cached_joint(model,h,z,targets,masks,budgets,directions,use_budget):
    order=torch.where(directions[:,None].bool(),torch.arange(63,-1,-1,device=h.device),torch.arange(64,device=h.device))
    sequence=targets.gather(1,order)
    context=model._contexts(h,z).gather(1,order[:,:,None].expand(-1,-1,model.memory_size+24))
    previous=torch.full_like(sequence,7);previous[:,1:]=sequence[:,:-1]
    inputs=torch.cat((context,model.token(previous)),-1)
    if use_budget:inputs=inputs+model.budget_projection(budgets.to(inputs.dtype))
    encoded,_=model.decoder(inputs,h[None]);raw=model.output(encoded)
    ordered_masks=masks.gather(1,order[:,:,None].expand(-1,-1,7))
    if not ordered_masks.gather(2,sequence[:,:,None]).all():raise ValueError('Target excluded by private mask')
    return raw.masked_fill(~ordered_masks,-torch.inf).log_softmax(-1).gather(2,sequence[:,:,None]).squeeze(-1).sum(-1)


def batch(model,games,device,arm,epoch=None):
    if arm not in ARMS:raise ValueError('Unknown order arm')
    rows=[(g,s) for g in games for s in g['streams']]
    features=np.zeros((max(len(s['features']) for _,s in rows),len(rows),23,8,8),np.float32)
    times=[];players=[];counts=[];targets=[];hidden=[];chosen=[];budgets=[];masks=[];reverse_masks=[];reverse_budgets=[]
    for i,(game,s) in enumerate(rows):
        features[:len(s['features']),i]=s['features'];n=len(s['decisions']);counts.append(n)
        times.extend(s['decisions']);players.extend([i]*n);targets.append(s['targets'])
        hidden.extend((~s['features'][s['decisions'],12]).sum((1,2)))
        selected=direction(game['id'],epoch) if arm=='mixture' and epoch is not None else 0
        chosen.extend([selected]*n)
        masks.append(s['masks' if arm=='raw' else 'reverse_masks' if selected else 'inventory_masks'])
        budgets.append(s['reverse_budgets' if selected else 'budgets'])
        if arm=='mixture' and epoch is None:
            reverse_masks.append(s['reverse_masks']);reverse_budgets.append(s['reverse_budgets'])
    states,spatial=model.sequence(torch.as_tensor(features,device=device))
    ti,pi=torch.as_tensor(times,device=device),torch.as_tensor(players,device=device)
    h,z=states[ti,pi],spatial[ti,pi]
    target=torch.as_tensor(np.concatenate(targets),dtype=torch.long,device=device)
    ds=torch.as_tensor(chosen,dtype=torch.long,device=device)
    ll=cached_joint(model,h,z,target,torch.as_tensor(np.concatenate(masks),device=device),
        torch.as_tensor(np.concatenate(budgets),dtype=torch.float32,device=device),ds,arm!='raw')
    if arm=='mixture' and epoch is None:
        reverse=cached_joint(model,h,z,target,torch.as_tensor(np.concatenate(reverse_masks),device=device),
            torch.as_tensor(np.concatenate(reverse_budgets),dtype=torch.float32,device=device),torch.ones_like(ds),True)
        ll=torch.logaddexp(ll,reverse)-np.log(2.)
    hidden=torch.as_tensor(hidden,device=device)
    return -ll/hidden.clamp_min(1),hidden>0,counts


@torch.no_grad()
def predict(model,games,arm,device='cpu',batch_games=4):
    model.eval();rows=[]
    for start in range(0,len(games),batch_games):
        group=games[start:start+batch_games];losses,valid,counts=batch(model,group,device,arm)
        losses,valid=losses.cpu().double().numpy(),valid.cpu().numpy();offset=0
        for game in group:
            streams=[]
            for s in game['streams']:
                n=len(s['decisions']);streams.append(dict(side=s['side'],times=s['decisions'].tolist(),nll=losses[offset:offset+n].tolist(),valid=valid[offset:offset+n].tolist()));offset+=n
            values={}
            for phase,lower in (('all',0),('post',24),('late',80)):
                means=[]
                for s in streams:
                    xs=[v for t,v,k in zip(s['times'],s['nll'],s['valid']) if k and t>=lower]
                    if xs:means.append(float(np.mean(xs)))
                values[phase]=float(np.mean(means)) if means else None
            rows.append(dict(id=game['id'],group=game['group'],values=values,streams=streams))
        assert offset==len(losses)
    return rows

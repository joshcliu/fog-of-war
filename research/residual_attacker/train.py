"""Terminal-reward PPO. All features are audited against private replay inputs."""
import json
import math
import chess
import numpy as np
import torch
from torch.nn import functional as F
from .policy import Memory,candidate_rows,batch


def replay_rows(replay,side,records):
    memory=Memory(side);rows=[];cursor=0
    for i,frame in enumerate(replay['frames'][:-1]):
        memory.observe(frame['white' if side else 'black'])
        if (frame['ply']%2==0)!=side:continue
        record=records[cursor];cursor+=1
        row=candidate_rows(record['offer'],memory)
        if not record['enabled']:row={'features':row['features'][:1],'moves':row['moves'][:1]}
        if row['moves']!=record['moves'] or not np.array_equal(row['features'],np.asarray(record['features'],dtype=np.float32)):
            raise ValueError('Private history feature replay mismatch')
        actual=replay['frames'][i+1]['move']
        if actual!=row['moves'][record['selected']] or actual!=record['move']:
            raise ValueError('Executed action differs from training record')
        row.update({k:record[k] for k in ('selected','logprob','value','enabled')})
        rows.append(row);memory.record(chess.Move.from_uci(actual))
    if cursor!=len(records) or not rows:raise ValueError('Incomplete decision trace')
    return rows


def advantages(rows,reward,gamma=.99,lam=.95):
    gae=0.;next_value=0.
    for i in range(len(rows)-1,-1,-1):
        delta=(reward if i==len(rows)-1 else 0)+gamma*next_value-rows[i]['value']
        gae=delta+gamma*lam*gae
        rows[i]['advantage']=gae;rows[i]['return']=gae+rows[i]['value'];next_value=rows[i]['value']


def update(model,optimizer,rows,rng):
    # Forced baseline decisions still transmit the outcome through GAE, but
    # have no policy gradient and are omitted from the optimizer minibatches.
    rows=[r for r in rows if r['enabled']]
    if not rows:raise ValueError('No trainable residual decisions')
    adv=np.asarray([r['advantage'] for r in rows]);scale=max(float(adv.std()),1e-6)
    for r in rows:r['normalizedAdvantage']=(r['advantage']-float(adv.mean()))/scale
    losses=[];kls=[]
    for epoch in range(4):
        order=rng.permutation(len(rows));epoch_kls=[]
        for start in range(0,len(order),128):
            part=[rows[int(i)] for i in order[start:start+128]]
            logits,values=model(*batch(part,'cuda'));dist=torch.distributions.Categorical(logits=logits)
            selected=torch.tensor([r['selected'] for r in part],device='cuda')
            old=torch.tensor([r['logprob'] for r in part],device='cuda')
            adv_t=torch.tensor([r['normalizedAdvantage'] for r in part],device='cuda',dtype=torch.float32)
            ret=torch.tensor([r['return'] for r in part],device='cuda',dtype=torch.float32)
            logp=dist.log_prob(selected);ratio=(logp-old).exp()
            loss=-torch.minimum(ratio*adv_t,ratio.clamp(.8,1.2)*adv_t).mean()+.5*F.mse_loss(values,ret)-.01*dist.entropy().mean()
            if not torch.isfinite(loss):raise ValueError('Nonfinite PPO loss')
            optimizer.zero_grad();loss.backward();torch.nn.utils.clip_grad_norm_(model.parameters(),.5);optimizer.step()
            kl=float(((ratio-1)-(logp-old)).mean().detach())
            losses.append(float(loss.detach()));kls.append(kl);epoch_kls.append(kl)
        if np.mean(epoch_kls)>.03:break
    return {'loss':float(np.mean(losses)),'approxKl':float(np.mean(kls)),'epochs':epoch+1,'decisions':len(rows)}


def save_model(path,model):
    torch.save({'state':{k:v.detach().cpu() for k,v in model.state_dict().items()}},path)

"""Recurrent PPO with full private-prefix replay on every minibatch.

No rollout hidden state is reused after weights change. Entire episodes are
unrolled from zero, so passive observations participate in the memory gradient.
"""
import numpy as np
import torch

from .private import CHANNELS
from .returns import advantages
from .optimization import ppo_loss
from .episodes import state_digest


def replay(model, episodes, device):
    if not episodes: raise ValueError('No player episodes')
    for e in episodes: e.validate()
    time_steps = max(len(e.features) for e in episodes)
    features = np.zeros((time_steps,len(episodes),CHANNELS,8,8),dtype=np.float32)
    for i,e in enumerate(episodes): features[:len(e.features),i] = e.features
    states, spatial = model.sequence(torch.as_tensor(features,device=device))
    row_time = np.concatenate([e.decision_steps for e in episodes])
    row_batch = np.concatenate([np.full(len(e.selected),i,dtype=np.int64) for i,e in enumerate(episodes)])
    width = max(len(a) for e in episodes for a in e.actions)
    count = len(row_time)
    actions = np.zeros((count,width,3),dtype=np.int64); mask=np.zeros((count,width),dtype=np.bool_)
    index=0
    for e in episodes:
        for legal in e.actions:
            actions[index,:len(legal)]=legal; mask[index,:len(legal)]=True; index+=1
    row_time=torch.as_tensor(row_time,device=device); row_batch=torch.as_tensor(row_batch,device=device)
    logits, values = model.decision(states[row_time,row_batch],spatial[row_time,row_batch],
        torch.as_tensor(actions,device=device),torch.as_tensor(mask,device=device))
    selected = torch.as_tensor(np.concatenate([e.selected for e in episodes]),device=device)
    return logits, values, selected


@torch.no_grad()
def audit_behavior(model, episodes, expected_digest, device, tolerance=3e-4, batch_players=4):
    if state_digest(model) != expected_digest:
        raise ValueError('Model differs from the rollout behavior policy')
    max_logprob=0.; max_value=0.; count=0
    for start in range(0,len(episodes),batch_players):
        group=episodes[start:start+batch_players]
        logits,values,selected=replay(model,group,device)
        actual=logits.log_softmax(-1).gather(1,selected[:,None]).squeeze(1)
        expected=torch.as_tensor(np.concatenate([e.logprob for e in group]),device=device)
        old_values=torch.as_tensor(np.concatenate([e.values for e in group]),device=device)
        max_logprob=max(max_logprob,float((actual-expected).abs().max()))
        max_value=max(max_value,float((values-old_values).abs().max()))
        count+=len(actual)
    if max(max_logprob,max_value)>tolerance:
        raise ValueError(f'Behavior history replay mismatch: logprob={max_logprob}, value={max_value}')
    return dict(decisions=count,maxLogprobError=max_logprob,maxValueError=max_value,tolerance=tolerance)


def update(model, optimizer, episodes, expected_digest, rng, device, *, epochs=4,
           batch_players=4, lam=.95, clip=.2, entropy_weight=.01, max_kl=.03):
    if epochs<1 or batch_players<1: raise ValueError('Invalid optimization schedule')
    audit=audit_behavior(model,episodes,expected_digest,device,batch_players=batch_players)
    targets=[]; all_adv=[]
    for e in episodes:
        reward=np.zeros(len(e.selected)); reward[-1]=e.reward
        done=np.zeros(len(reward),dtype=np.bool_); done[-1]=True
        adv,ret=advantages(reward,e.values,done,0.,gamma=1.,lam=lam)
        targets.append((adv,ret)); all_adv.extend(adv)
    mean=float(np.mean(all_adv)); std=max(float(np.std(all_adv)),1e-8)
    records=[]; stopped=False
    model.train()
    for epoch in range(epochs):
        order=rng.permutation(len(episodes))
        for start in range(0,len(order),batch_players):
            ids=order[start:start+batch_players]; group=[episodes[int(i)] for i in ids]
            logits,values,selected=replay(model,group,device)
            old=torch.as_tensor(np.concatenate([e.logprob for e in group]),device=device)
            adv=torch.as_tensor(np.concatenate([(targets[int(i)][0]-mean)/std for i in ids]),device=device)
            ret=torch.as_tensor(np.concatenate([targets[int(i)][1] for i in ids]),device=device)
            loss,metrics=ppo_loss(logits,selected,values,old,adv,ret,clip=clip,entropy_weight=entropy_weight)
            row={k:float(v) for k,v in metrics.items()}
            row.update(epoch=epoch, players=len(group), decisions=len(selected), loss=float(loss.detach()))
            if row['approximateKl']>max_kl:
                row['applied']=False; row['reason']='KL stop before applying minibatch'
                records.append(row); stopped=True; break
            optimizer.zero_grad(set_to_none=True); loss.backward()
            norm=torch.nn.utils.clip_grad_norm_(model.parameters(),.5,error_if_nonfinite=True)
            optimizer.step()
            if not all(torch.isfinite(p).all() for p in model.parameters()):
                raise ValueError('Nonfinite model after update')
            row.update(applied=True,gradientNorm=float(norm)); records.append(row)
        if stopped: break
    model.eval()
    return dict(behaviorAudit=audit, minibatches=records, klStopped=stopped,
                optimizerSteps=sum(r['applied'] for r in records),
                beforeDigest=expected_digest,afterDigest=state_digest(model),
                decisions=len(all_adv),advantageMean=mean,advantageStd=std,
                trainingMetricOnly=True)

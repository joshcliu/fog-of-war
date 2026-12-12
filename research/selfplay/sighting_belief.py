"""A stale-observation cache as input to a learned belief model.

The cache records what was seen, not where pieces currently are. No movement
inference, hidden-board sampling or hard support exclusion occurs here.
"""
import numpy as np
import torch
from torch import nn
from .private import CHANNELS
from .belief_model import HiddenSquares

SIGHTING_CHANNELS=9  # eight last-content classes (including unseen), plus age


def sighting_planes(features):
    """T,B,C,H,W -> T,B,9,H,W, strictly from observed prefix contents."""
    if features.ndim!=5 or tuple(features.shape[2:])!=(CHANNELS,8,8):
        raise ValueError('Expected canonical private features')
    batch=features.shape[1];device=features.device
    last=torch.full((batch,8,8),7,dtype=torch.long,device=device)
    age=features.new_full((batch,8,8),64)
    result=[]
    for event in features:
        visible=event[:,12]>0
        enemy=event[:,6:12]
        observed=torch.where(enemy.sum(1)>0,enemy.argmax(1)+1,0)
        last=torch.where(visible,observed,last)
        age=torch.where(visible,torch.zeros_like(age),(age+1).clamp_max(64))
        contents=torch.nn.functional.one_hot(last,num_classes=8).permute(0,3,1,2).to(features.dtype)
        result.append(torch.cat((contents,age[:,None]/64),1))
    return torch.stack(result)


class SightingBelief(HiddenSquares):
    def __init__(self,memory_size=64):
        super().__init__(memory_size)
        self.encoder=nn.Sequential(nn.Conv2d(CHANNELS+SIGHTING_CHANNELS,16,3,padding=1),nn.ReLU(),
                                   nn.Conv2d(16,16,3,padding=1),nn.ReLU())

    def sequence(self,features,*,use_sightings=True):
        extra=sighting_planes(features)
        if not use_sightings:extra=torch.zeros_like(extra)
        joined=torch.cat((features,extra),2)
        hidden=features.new_zeros((features.shape[1],self.memory_size))
        states,spatial=[],[]
        for event in joined:
            hidden,encoded=self.observe(event,hidden,reset=False)
            states.append(hidden);spatial.append(encoded)
        return torch.stack(states),torch.stack(spatial)


def private_batch(model,episodes,*,use_sightings=True):
    if not episodes:raise ValueError('Need complete private episodes')
    for episode in episodes:episode.validate()
    device=next(model.parameters()).device
    features=np.zeros((max(len(e.features) for e in episodes),len(episodes),CHANNELS,8,8),np.float32)
    for i,episode in enumerate(episodes):features[:len(episode.features),i]=episode.features
    states,spatial=model.sequence(torch.as_tensor(features,device=device),use_sightings=use_sightings)
    times=torch.as_tensor(np.concatenate([e.decision_steps for e in episodes]),device=device)
    players=torch.as_tensor(np.concatenate([np.full(len(e.selected),i,np.int64) for i,e in enumerate(episodes)]),device=device)
    return model.decode(states[times,players],spatial[times,players])

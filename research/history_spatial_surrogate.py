"""Opt-in spatial candidate/context scoring; preserves exact sampler semantics."""
from collections import Counter,OrderedDict
import math,time
import numpy as np
import torch
from torch import nn
from research.history_bridge_surrogate import (
    ContextPotential,SurrogatePotential,SurrogateHistorySampler,context,hypothesis,FLOOR,LOG_FLOOR)


class SpatialPotential(nn.Module):
    def __init__(self):
        super().__init__()
        self.encoder=nn.Sequential(nn.Conv2d(51,16,3,padding=1),nn.ReLU(),
                                   nn.Conv2d(16,16,3,padding=1),nn.ReLU())
        self.embedding=nn.Embedding(13,8)
        self.interactions=nn.Sequential(nn.Conv2d(24,24,3,padding=1),nn.ReLU(),
            nn.Conv2d(24,24,3,padding=2,dilation=2),nn.ReLU(),
            nn.Conv2d(24,16,3,padding=4,dilation=4),nn.ReLU())
        self.head=nn.Sequential(nn.Linear(60,64),nn.ReLU(),nn.Linear(64,1))

    def encode(self,ctx):return self.encoder(ctx)

    def finish(self,spatial,board,metadata):
        pieces=self.embedding(board).transpose(1,2).reshape(-1,8,8,8)
        joint=self.interactions(torch.cat((spatial,pieces),dim=1))
        features=torch.cat((joint.mean((2,3)),joint.amax((2,3)),spatial.mean((2,3)),metadata),dim=1)
        logits=self.head(features).squeeze(1)
        return LOG_FLOOR-LOG_FLOOR*torch.sigmoid(logits)

    def forward(self,ctx,board,metadata):return self.finish(self.encode(ctx),board,metadata)


class CachedSpatialPotential:
    def __init__(self,query,model,capacity=4096):
        self.query=query;self.end=len(query.observations)-1;self.floor=FLOOR
        self.model=model;self.capacity=capacity;self.cache=OrderedDict()
        self.calls=0;self.hits=0;self.batches=0;self.headBatches=0;began=time.monotonic()
        with torch.inference_mode():
            if self.end:self.contexts=model.encode(torch.from_numpy(np.stack([context(query,d) for d in range(self.end)])))
        self.contextSeconds=time.monotonic()-began

    def values(self,states):
        result=[None]*len(states);missing={}
        for i,(fen,keys,depth) in enumerate(states):
            self.calls+=1
            if depth==self.end:result[i]=1.;continue
            key=(fen,depth,Counter(keys)[keys[-1]])
            if key in self.cache:
                self.hits+=1;self.cache.move_to_end(key);result[i]=self.cache[key]
            else:missing.setdefault(key,[]).append(i)
        if missing:
            entries=list(missing);codes=[];metadata=[]
            for fen,depth,repetition in entries:
                code,meta=hypothesis(fen,self.query.side,depth,self.end,repetition)
                codes.append(code);metadata.append(meta)
            with torch.inference_mode():
                depths=torch.tensor([key[1] for key in entries],dtype=torch.int64)
                values=self.model.finish(self.contexts[depths],torch.from_numpy(np.stack(codes)),
                    torch.from_numpy(np.stack(metadata))).double().exp().numpy()
            self.headBatches+=1
            for key,value in zip(entries,values):
                value=float(value);assert math.isfinite(value) and self.floor-1e-8<=value<=1.
                self.cache[key]=value
                for i in missing[key]:result[i]=value
                if len(self.cache)>self.capacity:self.cache.popitem(last=False)
        return result

    def value(self,fen,keys,depth):return self.values([(fen,keys,depth)])[0]


def make_model(kind):
    if kind=='additive':return ContextPotential()
    if kind=='spatial':return SpatialPotential()
    raise ValueError(kind)


def make_potential(query,model):
    return CachedSpatialPotential(query,model) if isinstance(model,SpatialPotential) else SurrogatePotential(query,model)


class SpatialHistorySampler(SurrogateHistorySampler):
    def __init__(self,*args,model=None,library,**kwargs):
        super().__init__(*args,model=None,library=library,**kwargs)
        if model is not None:
            self.mode='twisted'
            self.bridge=make_potential(self.query,model)

    def export(self):
        value=super().export()
        if self.bridge is not None:
            value['surrogate']['schema']='spatial-potential-v1' if isinstance(self.bridge,CachedSpatialPotential) else 'context-potential-v1'
        return value

"""Cheap context-conditioned surrogate for a frozen short-window potential.

This is an inference proposal/resampling component, not a playing policy or a
replacement for legal-history checks. Context contains only already-observed
private observations and recorded own interventions. Candidate boards are
hypotheses. Endpoint potential is exactly one; all other values are positive.
"""
from collections import Counter,OrderedDict
import math,time
import numpy as np
import torch
from torch import nn

from research.history_bridge import BridgeHistorySampler

FLOOR=.01
LOG_FLOOR=math.log(FLOOR)


def tokens(text,side,private=False):
    alphabet=('?-PNBRQKpnbrqk' if private else '-PNBRQKpnbrqk')
    if len(text)!=64: raise ValueError('Expected a1-to-h8 board text')
    if not side:
        text=''.join(text[s^56].swapcase() for s in range(64))
    return np.array([alphabet.index(c) for c in text],dtype=np.int64)


def context(query,depth):
    """Three future entries of this fixed, already-observed query prefix."""
    out=np.zeros((51,8,8),dtype=np.float32);own=dict(query.own_moves)
    for lag in range(1,4):
        ply=depth+lag
        if ply>=len(query.observations):continue
        code=tokens(query.observations[ply],query.side,True)
        out[(lag-1)*14+code,np.arange(64)//8,np.arange(64)%8]=1.
        out[42+lag-1]=1.
        if ply in own:
            move=own[ply]
            for offset,square in enumerate((move[:2],move[2:4])):
                sq=ord(square[0])-97+8*(int(square[1])-1)
                if not query.side:sq^=56
                out[45+(lag-1)*2+offset,sq//8,sq%8]=1.
    return out


def hypothesis(fen,side,depth,end,repetition):
    fields=fen.split();board=['-']*64
    for rank,row in enumerate(fields[0].split('/')):
        file=0
        for c in row:
            if c=='~':continue
            if c.isdigit():file+=int(c)
            else:board[(7-rank)*8+file]=c;file+=1
        assert file==8
    code=tokens(''.join(board),side)
    rights=fields[2];ep=fields[3];ep_sq=None if ep=='-' else ord(ep[0])-97+8*(int(ep[1])-1)
    if ep_sq is not None and not side:ep_sq^=56
    rights_order='KQkq' if side else 'kqKQ'
    meta=np.array([float((fields[1]=='w')==side),min(int(fields[4]),100)/100,
        depth/256,(end-depth)/64,min(repetition,3)/3,
        *[float(r in rights) for r in rights_order],
        0. if ep_sq is None else (ep_sq%8+1)/8,
        0. if ep_sq is None else (ep_sq//8+1)/8,float(ep_sq is not None)],dtype=np.float32)
    return code,meta


class ContextPotential(nn.Module):
    def __init__(self):
        super().__init__()
        self.encoder=nn.Sequential(nn.Conv2d(51,16,3,padding=1),nn.ReLU(),
                                   nn.Conv2d(16,16,3,padding=1),nn.ReLU())
        self.coefficients=nn.Conv2d(16,13*8,1)
        self.head=nn.Sequential(nn.Linear(8+16+12,32),nn.ReLU(),nn.Linear(32,1))

    def encode(self,x):
        spatial=self.encoder(x)
        coefficients=self.coefficients(spatial).reshape(-1,13,8,64).permute(0,3,1,2)
        return coefficients,spatial.mean((2,3))

    def finish(self,coefficients,summary,board,metadata):
        chosen=coefficients.gather(2,board[:,:,None,None].expand(-1,-1,1,8)).squeeze(2)
        features=torch.cat((chosen.sum(1)/8,summary,metadata),dim=1)
        logits=self.head(features).squeeze(1)
        return LOG_FLOOR-LOG_FLOOR*torch.sigmoid(logits)

    def forward(self,ctx,board,metadata):
        c,s=self.encode(ctx);return self.finish(c,s,board,metadata)


class SurrogatePotential:
    """Context CNN once per fixed query; cached NumPy head for each hypothesis."""
    def __init__(self,query,model,capacity=4096):
        self.query=query;self.end=len(query.observations)-1;self.floor=FLOOR
        self.capacity=capacity;self.cache=OrderedDict();self.calls=0;self.hits=0;self.batches=0
        self.model=model;began=time.monotonic()
        with torch.inference_mode():
            x=torch.from_numpy(np.stack([context(query,d) for d in range(self.end)])) if self.end else None
            if x is not None:
                a,b=model.encode(x);self.coefficients=a.numpy();self.summaries=b.numpy()
        self.contextSeconds=time.monotonic()-began
        self.w1=model.head[0].weight.detach().numpy().T.copy();self.b1=model.head[0].bias.detach().numpy().copy()
        self.w2=model.head[2].weight.detach().numpy().T.copy();self.b2=model.head[2].bias.detach().numpy().copy()
        self.headBatches=0

    def values(self,states):
        result=[None]*len(states);missing={}
        for i,(fen,keys,depth) in enumerate(states):
            self.calls+=1
            if depth==self.end:result[i]=1.;continue
            # Rules state/history remains with the exact sampler. The surrogate
            # deliberately compresses repetition to the current count; this is
            # an approximation, and cannot prune or declare compatibility.
            repetition=Counter(keys)[keys[-1]]
            key=(fen,depth,repetition)
            if key in self.cache:
                self.hits+=1;self.cache.move_to_end(key);result[i]=self.cache[key]
            elif key in missing:missing[key].append(i)
            else:missing[key]=[i]
        if missing:
            entries=list(missing);codes=[];meta=[]
            for fen,depth,repetition in entries:
                b,m=hypothesis(fen,self.query.side,depth,self.end,repetition);codes.append(b);meta.append(m)
            depths=np.array([k[1] for k in entries]);boards=np.stack(codes)
            c=self.coefficients[depths]
            chosen=c[np.arange(len(entries))[:,None],np.arange(64)[None,:],boards,:]
            features=np.concatenate((chosen.sum(1)/8,self.summaries[depths],np.stack(meta)),axis=1)
            hidden=np.maximum(features@self.w1+self.b1,0.)
            logits=(hidden@self.w2+self.b2).reshape(-1).astype(np.float64)
            sigmoid=np.empty_like(logits);positive=logits>=0
            sigmoid[positive]=1/(1+np.exp(-logits[positive]))
            exp=np.exp(logits[~positive]);sigmoid[~positive]=exp/(1+exp)
            values=np.exp(LOG_FLOOR-LOG_FLOOR*sigmoid);self.headBatches+=1
            for key,value in zip(entries,values):
                value=float(value);assert self.floor<=value<=1 and math.isfinite(value)
                self.cache[key]=value
                for i in missing[key]:result[i]=value
                if len(self.cache)>self.capacity:self.cache.popitem(last=False)
        return result

    def value(self,fen,keys,depth):return self.values([(fen,keys,depth)])[0]


class SurrogateHistorySampler(BridgeHistorySampler):
    def __init__(self,*args,model=None,library,**kwargs):
        super().__init__(*args,library=library,mode='off' if model is None else 'twisted',**kwargs)
        if model is not None:self.bridge=SurrogatePotential(self.query,model)

    def _finish_particle(self):
        task=self.pending
        if self.bridge is not None and task['compatible'] and 'parentPotential' not in task:
            parent=task['parent']
            states=[(parent.current_fen,parent.repetition_keys,self.depth)]
            states.extend((fen,keys,self.depth+1) for _,fen,keys in task['compatible'])
            values=self.bridge.values(states)
            task['parentPotential']=values[0];task['childPotentials']=values[1:]
            return
        super()._finish_particle()

    def export(self):
        out=super().export()
        if self.bridge is not None:
            out['surrogate']=dict(schema='context-potential-v1',contextSeconds=self.bridge.contextSeconds,
                headBatches=self.bridge.headBatches,modelRole='positive short-window surrogate',
                exactCompatibilityOnlyInRules=True,endpointPotential=1.)
        return out

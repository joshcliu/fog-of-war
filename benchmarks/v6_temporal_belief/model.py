"""Eight private observations embedded per square beside the existing summary."""
import torch
from torch import nn
from torch.nn import functional as F
from benchmarks.v6_simulated_belief.model import Belief


class TemporalBelief(Belief):
    def __init__(self, ordered, width=64):
        super().__init__(width)
        self.ordered = ordered
        self.view_embedding = nn.Embedding(14,4)
        self.time_projection = nn.Conv2d(32,width,1,bias=False)

    def forward(self,x):
        current,last=x[:,0].long(),x[:,1].long()
        features=torch.cat((F.one_hot(current,14).transpose(1,2),F.one_hot(last,7).transpose(1,2),
            torch.log1p(x[:,2:9].float())/5.27,x[:,9:11],x[:,11:17].float()/8,x[:,17:18].float()/160),1)
        window=x[:,18:26].long() if self.ordered else current[:,None].expand(-1,8,-1)
        embedded=self.view_embedding(window).permute(0,1,3,2).reshape(len(x),32,8,8)
        h=self.local(self.project(features.reshape(len(x),-1,8,8))+self.time_projection(embedded)+self.position)
        h=self.global_mix(h.flatten(2).transpose(1,2)).transpose(1,2).reshape_as(h)
        logits=self.out(h).flatten(2).transpose(1,2)
        hidden=current==13
        king=logits[:,:,6].masked_fill(~hidden,-1e4).softmax(-1)*(~(current==12).any(1))[:,None]
        return torch.cat((logits[:,:,:6].softmax(-1)*(1-king[:,:,None]),king[:,:,None]),-1)


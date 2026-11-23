"""Private square marginals with a board-wide distribution for an unseen king."""
import torch
from torch import nn
from torch.nn import functional as F


class Residual(nn.Module):
    def __init__(self,width,dilation):
        super().__init__()
        self.block = nn.Sequential(nn.GroupNorm(8,width),nn.SiLU(),
            nn.Conv2d(width,width,3,padding=dilation,dilation=dilation),
            nn.GroupNorm(8,width),nn.SiLU(),nn.Conv2d(width,width,3,padding=1))

    def forward(self,x):
        return x+self.block(x)


class Belief(nn.Module):
    def __init__(self,width=64):
        super().__init__()
        self.project = nn.Conv2d(14+7+7+2+6+1,width,1)
        self.position = nn.Parameter(torch.randn(1,width,8,8)*.02)
        self.local = nn.Sequential(Residual(width,1),Residual(width,2))
        self.global_mix = nn.TransformerEncoderLayer(width,4,128,dropout=0,
                                                       activation="gelu",batch_first=True,norm_first=True)
        self.out = nn.Sequential(Residual(width,1),nn.GroupNorm(8,width),nn.SiLU(),nn.Conv2d(width,7,1))

    def forward(self,x):
        current,last=x[:,0].long(),x[:,1].long()
        features = torch.cat((F.one_hot(current,14).transpose(1,2),F.one_hot(last,7).transpose(1,2),
            torch.log1p(x[:,2:9].float())/5.27,x[:,9:11],x[:,11:17].float()/8,
            x[:,17:18].float()/160),1)
        h=self.local(self.project(features.reshape(len(x),-1,8,8))+self.position)
        h=self.global_mix(h.flatten(2).transpose(1,2)).transpose(1,2).reshape_as(h)
        logits=self.out(h).flatten(2).transpose(1,2)
        hidden=current==13
        king_hidden=~(current==12).any(1)
        king_logit=logits[:,:,6].masked_fill(~hidden,-1e4)
        king=king_logit.softmax(-1)*king_hidden[:,None]
        rest=logits[:,:,:6].softmax(-1)*(1-king[:,:,None])
        return torch.cat((rest,king[:,:,None]),-1)


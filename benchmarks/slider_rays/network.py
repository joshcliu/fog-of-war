"""Compact private action-conditioned convolutional attack predictor."""
import torch
from torch import nn
from torch.nn import functional as F
from benchmarks.slider_rays.features import SYMBOLS, FEATURE_CHANNELS


def planes(packed, locations, history):
    s=len(SYMBOLS)
    board,last,age=packed.unbind(1)
    current=F.one_hot(board.long(),s).transpose(1,2).float()
    remembered=F.one_hot(last.long(),s).transpose(1,2).float()
    recency=torch.exp2(-age.float()/8).unsqueeze(1)
    if not history:
        remembered=torch.zeros_like(remembered)
        recency=torch.zeros_like(recency)
    pointers=F.one_hot(locations.long(),64).float()
    return torch.cat((current,remembered,recency,pointers),dim=1).reshape(-1,FEATURE_CHANNELS,8,8)


class RayNet(nn.Module):
    def __init__(self):
        super().__init__()
        self.layers=nn.ModuleList([nn.Conv2d(FEATURE_CHANNELS if i==0 else 32,32,3,padding=1) for i in range(4)])
        self.out=nn.Linear(64,10)

    def forward(self, x, locations):
        for layer in self.layers:
            x=torch.relu(layer(x))
        flat=x.flatten(2)
        ids=locations[:,2].long().view(-1,1,1).expand(-1,32,1)
        king=flat.gather(2,ids).squeeze(2)
        return self.out(torch.cat((king,flat.mean(dim=2)),dim=1))

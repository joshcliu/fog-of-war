"""Small current-private-view action prior. It has no value or search head."""
import torch
from torch import nn

from .private import CHANNELS


class MovePrior(nn.Module):
    def __init__(self):
        super().__init__()
        self.encoder = nn.Sequential(nn.Conv2d(CHANNELS,32,3,padding=1),nn.ReLU(),
                                     nn.Conv2d(32,32,3,padding=1),nn.ReLU())
        self.summary = nn.Sequential(nn.Flatten(),nn.Linear(32*64,64),nn.Tanh())
        self.square = nn.Embedding(64,8)
        self.promotion = nn.Embedding(5,8)
        self.actor = nn.Sequential(nn.Linear(64+64+16+8,128),nn.ReLU(),nn.Linear(128,1))

    def forward(self, features, actions, mask):
        if mask.dtype != torch.bool or mask.ndim != 2 or not mask.any(dim=1).all():
            raise ValueError('Each query requires at least one legal action')
        spatial = self.encoder(features)
        summary = self.summary(spatial)
        squares = spatial.flatten(2).transpose(1,2)
        origin = squares.gather(1,actions[:,:,0,None].expand(-1,-1,32))
        target = squares.gather(1,actions[:,:,1,None].expand(-1,-1,32))
        joined = torch.cat((summary[:,None,:].expand(-1,actions.shape[1],-1), origin,target,
                            self.square(actions[:,:,0]),self.square(actions[:,:,1]),
                            self.promotion(actions[:,:,2])),dim=-1)
        logits = self.actor(joined).squeeze(-1).masked_fill(~mask,-torch.inf)
        probabilities = .8*torch.softmax(logits,dim=-1)+.2*mask/mask.sum(dim=-1,keepdim=True)
        return probabilities

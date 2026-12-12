"""Experimental private policies with explicit last-action context.

All arms retain the last own action. Short arms omit only clock; no actor sees
hidden positions, opponent observations, stale-piece memory or recurrent state.
The larger policy uses square-to-square attention, not a whole-board evaluator.
"""
import math
import torch
from torch import nn
from benchmarks.public_policy.learning_data import arrays
from benchmarks.public_policy.learning_model import Policy
from research.private_rollout_policy import feature as restricted_feature

ARMS = ('small-clock', 'small-short', 'attention-clock', 'attention-short')
FIELDS = frozenset(('side', 'view', 'rights', 'ep', 'ply', 'legal', 'lastOwnMove'))


def feature(private):
    if set(private) != FIELDS:
        raise ValueError('Expected only the short-context private-policy schema')
    result = restricted_feature({k:v for k,v in private.items() if k != 'lastOwnMove'})
    result['lastOwnMove'] = private['lastOwnMove']
    return result


def private_arrays(rows):
    return arrays([{'features': feature(r)} for r in rows])


class SmallPolicy(Policy):
    def __init__(self, clock):
        super().__init__('current'); self.clock = clock

    def forward(self, features, actions, descriptors, mask):
        if not self.clock:
            features = features.clone(); features[:, 18] = 0
        return super().forward(features, actions, descriptors, mask)


class Block(nn.Module):
    def __init__(self, dimension=96, heads=4):
        super().__init__(); self.heads = heads; self.dimension = dimension
        self.norm1 = nn.LayerNorm(dimension); self.qkv = nn.Linear(dimension, 3*dimension)
        self.projection = nn.Linear(dimension, dimension); self.norm2 = nn.LayerNorm(dimension)
        self.feedforward = nn.Sequential(nn.Linear(dimension, 2*dimension), nn.GELU(), nn.Linear(2*dimension, dimension))

    def forward(self, x):
        batch, squares, _ = x.shape; width = self.dimension//self.heads
        q,k,v = self.qkv(self.norm1(x)).reshape(batch,squares,3,self.heads,width).permute(2,0,3,1,4).unbind(0)
        weights = torch.softmax(torch.matmul(q,k.transpose(-1,-2))/math.sqrt(width),dim=-1)
        attention = torch.matmul(weights,v).transpose(1,2).reshape(batch,squares,self.dimension)
        x = x+self.projection(attention)
        return x+self.feedforward(self.norm2(x))


class AttentionPolicy(nn.Module):
    def __init__(self, clock):
        super().__init__(); self.clock = clock; dimension = 96
        self.input = nn.Linear(20, dimension)
        self.position = nn.Parameter(torch.randn(1,64,dimension)/math.sqrt(dimension))
        self.blocks = nn.Sequential(*(Block(dimension,4) for _ in range(3)))
        self.norm = nn.LayerNorm(dimension); self.promotion = nn.Embedding(5,8)
        self.linear = nn.Linear(20,1,bias=False)
        self.actor = nn.Sequential(nn.Linear(3*dimension+8+20,dimension),nn.GELU(),nn.Linear(dimension,1))

    def forward(self, features, actions, descriptors, mask):
        visible = features[:,:20].clone()
        if not self.clock: visible[:,18] = 0
        squares = self.norm(self.blocks(self.input(visible.flatten(2).transpose(1,2))+self.position))
        summary = squares.mean(1); width = squares.shape[-1]
        a = squares.gather(1,actions[:,:,0,None].expand(-1,-1,width))
        b = squares.gather(1,actions[:,:,1,None].expand(-1,-1,width))
        joined = torch.cat((summary[:,None,:].expand(-1,actions.shape[1],-1),a,b,self.promotion(actions[:,:,2]),descriptors),dim=-1)
        logits = (self.actor(joined)+self.linear(descriptors)).squeeze(-1).masked_fill(~mask,-torch.inf)
        return .9*torch.softmax(logits,dim=-1)+.1*mask/mask.sum(-1,keepdim=True)


def model(arm):
    if arm not in ARMS: raise ValueError(arm)
    return (SmallPolicy if arm.startswith('small-') else AttentionPolicy)(arm.endswith('-clock'))

"""A board-attention player with an action distribution, king exposure and terminal value."""
from pathlib import Path
import numpy as np
import torch
from torch import nn
from torch.nn import functional as F
from research.joint_history_player import PrivateHistory


class BoardLayer(nn.Module):
    def __init__(self, width):
        super().__init__()
        self.pre = nn.LayerNorm(width)
        self.qkv = nn.Linear(width, 3*width)
        self.merge = nn.Linear(width,width)
        self.ff = nn.Sequential(nn.LayerNorm(width),nn.Linear(width,256),nn.GELU(),nn.Linear(256,width))

    def forward(self, board):
        b,n,w = board.shape
        q,k,v = self.qkv(self.pre(board)).view(b,n,3,4,w//4).permute(2,0,3,1,4).unbind(0)
        context = F.scaled_dot_product_attention(q,k,v).transpose(1,2).reshape(b,n,w)
        board = board+self.merge(context)
        return board+self.ff(board)


class Apprentice(nn.Module):
    def __init__(self):
        super().__init__()
        w=96
        self.symbol=nn.Embedding(14,12)
        self.input=nn.Linear(7*12+3,w)
        self.rank=nn.Embedding(8,w);self.file=nn.Embedding(8,w)
        self.register_buffer("squares",torch.arange(64))
        self.blocks=nn.Sequential(*(BoardLayer(w) for _ in range(3)),nn.LayerNorm(w))
        self.role=nn.Embedding(6,12);self.promotion=nn.Embedding(6,4)
        self.displacement=nn.Embedding(15*15,24)
        self.score=nn.Sequential(nn.Linear(4*w+40,160),nn.GELU(),nn.Linear(160,2))
        self.value=nn.Sequential(nn.Linear(2*w,96),nn.GELU(),nn.Linear(96,1))

    def forward(self,tokens,context,actions):
        features=self.symbol(tokens.long()).transpose(1,2).flatten(2)
        board=self.input(torch.cat((features,context.transpose(1,2)),dim=-1))
        board=self.blocks(board+self.rank(self.squares//8)+self.file(self.squares%8))
        rows=torch.arange(len(board),device=board.device)
        king_index=(tokens[:,0]==7).long().argmax(1)
        king=board[rows,king_index]
        pooled=board.mean(1)
        src,dst,role,prom=actions.long().unbind(2)
        delta=(dst//8-src//8+7)*15+(dst%8-src%8+7)
        shape=(-1,src.size(1),-1)
        act=torch.cat((board[rows[:,None],src],board[rows[:,None],dst],king[:,None].expand(shape),
                       pooled[:,None].expand(shape),self.role(role),self.promotion(prom),self.displacement(delta)),dim=-1)
        logits,risk=self.score(act).unbind(-1)
        return logits,risk,self.value(torch.cat((king,pooled),dim=-1)).squeeze(-1)

    @staticmethod
    def played(logits,risk,mask):
        return (logits+F.logsigmoid(-risk)).masked_fill(~mask,-torch.inf)


class ApprenticeSeat:
    def __init__(self,white,path):
        self.history=PrivateHistory(white)
        self.model=Apprentice()
        self.model.load_state_dict(torch.load(Path(path),map_location="cpu",weights_only=True))
        self.model.eval()

    @torch.inference_mode()
    def choose(self):
        moves=sorted(self.history.tracker.legal_moves(),key=lambda m:m.uci())
        tokens,context,actions=self.history.encode(moves)
        logits,risk,value=self.model(*(torch.from_numpy(x)[None] for x in (tokens,context,actions)))
        scores=self.model.played(logits,risk,torch.ones_like(risk,dtype=torch.bool))
        if not torch.isfinite(scores).all():
            raise ValueError("Nonfinite apprentice score")
        i=int(scores.argmax())
        return moves[i],dict(legal=len(moves),risk=float(risk[0,i].sigmoid()),value=float(value.sigmoid()[0]))

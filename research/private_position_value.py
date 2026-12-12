"""Incremental private board representation and a small spatial continuation-value network."""
from dataclasses import dataclass
import numpy as np


@dataclass
class PrivateMemory:
    side: bool
    ply: int
    latest: np.ndarray
    seen_at: np.ndarray
    own_from: int
    own_to: int

    @classmethod
    def start(cls, side):
        return cls(side, -1, np.full(64, "-", dtype="U1"), np.full(64,-10000,dtype=np.int32), -1,-1)

    def copy(self):
        return PrivateMemory(self.side,self.ply,self.latest.copy(),self.seen_at.copy(),self.own_from,self.own_to)

    def record_move(self, move):
        def sq(text):
            return ord(text[0])-97+8*(int(text[1])-1)
        self.own_from,self.own_to=sq(move[:2]),sq(move[2:4])

    def observe(self, view):
        if len(view)!=64 or set(view)-set("PNBRQKpnbrqk?-"):
            raise ValueError("Invalid private board view")
        self.ply+=1
        current=np.asarray(list(view))
        visible=current!="?"
        self.latest[visible]=current[visible]
        self.seen_at[visible]=self.ply

    def planes(self):
        # Unsigned bytes keep a large corpus compact until the tensor reaches the device.
        out=np.zeros((30,64),dtype=np.uint8)
        age=self.ply-self.seen_at
        visible=age==0
        squares=np.arange(64) if self.side else np.arange(64)^56
        pieces="PNBRQKpnbrqk" if self.side else "pnbrqkPNBRQK"
        recency=np.rint(255*np.exp(-age/12.)).astype(np.uint8)
        for i,symbol in enumerate(pieces):
            where=self.latest==symbol
            out[i,squares[visible & where]]=255
            stale=~visible & where
            out[12+i,squares[stale]]=recency[stale]
        out[24,squares[visible]]=255
        out[25,squares[~visible]]=recency[~visible]
        if self.own_from>=0:
            out[26,squares[self.own_from]]=255
            out[27,squares[self.own_to]]=255
        out[28]=round(255*min(self.ply,160)/160)
        out[29]=255 if self.side else 0
        return out.reshape(30,8,8)


def network():
    from torch import nn
    return nn.Sequential(nn.Conv2d(30,32,3,padding=1),nn.SiLU(),
                         nn.Conv2d(32,48,3,padding=1),nn.SiLU(),
                         nn.Conv2d(48,48,3,padding=1),nn.SiLU(),
                         nn.Flatten(),nn.Linear(48*8*8,64),nn.SiLU(),nn.Linear(64,1))


def normalize(raw, history):
    x=raw.float()/255.
    if not history:
        x[:,12:24]=0.
        x[:,25:28]=0.
    return x

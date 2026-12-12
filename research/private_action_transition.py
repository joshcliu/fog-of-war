"""Predict consequences of a legal move from the acting player's private memory alone."""
import numpy as np
from research.private_position_value import PrivateMemory


def encode_action(memory, move):
    x=memory.planes()
    marks=np.zeros((4,8,8),dtype=np.uint8)
    for i,square in enumerate((move[:2],move[2:4])):
        index=ord(square[0])-97+8*(int(square[1])-1)
        index=index if memory.side else index^56
        marks[i].flat[index]=255
    if len(move)>4:
        marks[2].fill({"q":255,"r":192,"b":128,"n":64}[move[4]])
    distance=max(abs(ord(move[0])-ord(move[2])),abs(int(move[1])-int(move[3])))
    marks[3].fill(round(255*distance/7))
    return np.concatenate((x,marks))


def facts(x):
    """Exactly observable at the next decision, including captures of our pieces."""
    counts=x[:12].sum(axis=(1,2),dtype=np.float64)/255.
    scale=np.array([8.,2.,2.,2.,1.,1.])
    return np.concatenate((counts[:6]/scale,counts[6:]/scale,[x[24].mean()/255.]))


def network():
    from torch import nn
    return nn.Sequential(nn.Conv2d(34,32,3,padding=1),nn.SiLU(),
                        nn.Conv2d(32,48,3,padding=1),nn.SiLU(),nn.Flatten(),
                        nn.Linear(48*8*8,64),nn.SiLU(),nn.Linear(64,14))


def independent_memory(private):
    mem=PrivateMemory.start(private["side"]=="white")
    for i,view in enumerate(private["observations"]):
        mem.observe(view)
        if str(i) in private["ownMoves"]:mem.record_move(private["ownMoves"][str(i)])
    return mem

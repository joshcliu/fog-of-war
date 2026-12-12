"""Score legal moves from a private observation sequence with a distilled future search value."""
import chess
import numpy as np
from research.private_opponent_style import context, WORTH


def features(views, white, action):
    view = views[-1]
    move = chess.Move.from_uci(action)
    origin, dest = move.from_square, move.to_square
    actual = view[origin].lower()
    assert actual in WORTH and view[origin].isupper() == white
    recent = 0
    own = "PNBRQK" if white else "pnbrqk"
    for i in range(max(1, len(views)-12), len(views)):
        if (i%2==0) == white:
            recent += sum(views[i-1].count(p) for p in own) > sum(views[i].count(p) for p in own)
    phase, loss, _, capture, threatened, others = context(view, action, white, len(views)-1, recent)
    flipped = (lambda s:s) if white else chess.square_mirror
    a, b = flipped(origin), flipped(dest)
    geometry = [a%8/7, a//8/7, b%8/7, b//8/7, (b//8-a//8)/7, abs(b%8-a%8)/7]
    moved = [float(actual==p) for p in "pnbrqk"]
    captured = [float(view[dest].lower()==p) for p in "pnbrq"]
    inv = [view.count(p)/8 for p in own + own.swapcase()]
    surround = []
    for dr,df in ((0,0),(-1,-1),(-1,0),(-1,1),(0,-1),(0,1),(1,-1),(1,0),(1,1)):
        x,y = b%8+df,b//8+dr
        enemy_value = visible = age = 0.
        if 0<=x<8 and 0<=y<8:
            sq=flipped(8*y+x)
            for offset, hist in enumerate(reversed(views[-9:])):
                ch=hist[sq]
                if ch!="?":
                    visible=float(offset==0)
                    if ch.isalpha() and ch.isupper()!=white:
                        enemy_value=(WORTH[ch.lower()] if ch.lower()!="k" else 10)/10
                    age=(9-offset)/9
                    break
        surround.extend([enemy_value,visible,age])
    basic = [*geometry,*moved,*captured,*inv,*surround,phase/3,loss/2,capture,threatened,others/2,
             float(bool(move.promotion)),view.count("?")/64]
    interactions=[v*threatened for v in moved]+[v*capture for v in moved]+[v*phase/3 for v in captured]
    return np.array(basic+interactions,dtype=np.float64)


class FutureSearchValue:
    def __init__(self, state):
        for k,v in state.items():
            setattr(self,k,np.asarray(v,dtype=float))

    def predict(self, features):
        z=np.clip((features-self.mean)/self.scale,-5,5)
        return np.clip(np.tanh(z@self.projection+self.bias)@self.weight+self.intercept,0,1)

    def artifact(self):
        return {k:v.tolist() for k,v in vars(self).items()}

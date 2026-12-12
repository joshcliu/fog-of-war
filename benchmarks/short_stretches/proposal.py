"""Score legal hidden actions using only a hypothetical board and our private transcript through the query."""
import math
import chess

SYMBOLS = "PNBRQKpnbrqk"
def key(view,s,p):
    v=view[s]
    return [float(v=="?"),float(v=="-"),float(v==p),float(v not in "?-" and v!=p)]

class Transcript:
    def __init__(self):
        self.views=[]; self.last=[]; self.seen=[]
    def append(self,v):
        assert len(v)==64 and not (set(v)-set("?-"+SYMBOLS))
        i=len(self.views)
        prev=self.last[-1] if i else "?"*64
        t=self.seen[-1] if i else [-1000]*64
        self.last.append("".join(a if a!="?" else b for a,b in zip(v,prev)))
        self.seen.append([i if a!="?" else t[s] for s,a in enumerate(v)])
        self.views.append(v)

def features(board,move,h,s,q):
    assert s<q<=s+5 and q<len(h.views)
    a,b=move.from_square,move.to_square
    pc=board.piece_at(a); p=pc.symbol(); dest=chess.piece_symbol(move.promotion) if move.promotion else p
    if pc.color: dest=dest.upper()
    af,ar,bf,br=a%8,a//8,b%8,b//8
    sign=1 if pc.color else -1
    x=[float(pc.piece_type==i) for i in range(1,7)]
    x += [af/7,(ar if pc.color else 7-ar)/7,bf/7,(br if pc.color else 7-br)/7,
          abs(af-bf)/7,(br-ar)*sign/7, float(board.is_capture(move)),float(board.is_castling(move)),
          float(bool(move.promotion)),float(board.is_en_passant(move)),min(s,100)/100,(q-s)/5]
    for sq,c in ((a,p),(b,dest)):
        x += key(h.last[s],sq,c)+[min(16,s-h.seen[s][sq])/16]
        for j in (s,s+1,min(s+2,q),min(s+3,q),q):
            x+=key(h.views[j],sq,c)
        x+=key(h.last[q],sq,c)+[min(16,q-h.seen[q][sq])/16]
    return x

class Net:
    def __init__(self,d):
        import numpy as np
        self.np=np
        self.w,self.b,self.v,self.c=[np.array(t,dtype='f') for t in d['weights']]
    def scores(self,x):
        np=self.np
        return (np.maximum(np.asarray(x,dtype='f')@self.w+self.b,0)@self.v+self.c).reshape(-1)

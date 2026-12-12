"""One-step private opponent model shared by history inference and forward search."""
from collections import Counter
import ctypes as C
import json
import math
from pathlib import Path


class Child(C.Structure):
    _fields_=[("fen",C.c_char*256),("reply",C.c_char*6),("modeled",C.c_double),("uniform",C.c_double)]


class Model:
    def __init__(self,library,odds,head):
        self.lib=C.CDLL(str(Path(library).resolve()))
        self.lib.context_menu.argtypes=[C.c_char_p,C.c_int,C.POINTER(C.c_uint32),C.c_int,
                                        C.POINTER(C.c_double),C.POINTER(C.c_double),C.POINTER(C.c_double)]
        self.lib.context_children.argtypes=[C.c_char_p]*5+[C.POINTER(C.c_double)]*2+[C.POINTER(Child),C.c_int]
        for function in (self.lib.context_menu,self.lib.context_children):function.restype=C.c_int
        assert len(odds)==4096 and all(math.isfinite(v) and v>0 for v in odds)
        assert head["alphabet"]=="PNBRQKpnbrqk?-#" and len(head["weights"])==1620
        assert all(math.isfinite(v) for v in head["weights"])
        self.logits=(C.c_double*4096)(*map(math.log,odds))
        self.weights=(C.c_double*1620)(*head["weights"])
        self.edges=(Child*512)()

    @classmethod
    def load(cls,library,odds,head):
        return cls(library,json.loads(Path(odds).read_text()),json.loads(Path(head).read_text()))

    def probabilities(self,view,side,keys):
        if not keys:return []
        n=len(keys);out=(C.c_double*n)()
        keys=(C.c_uint32*n)(*keys)
        if self.lib.context_menu(view.encode(),int(side),keys,n,self.logits,self.weights,out)!=n:
            raise ValueError("private menu cannot be scored")
        return list(out)

    def children(self,fen,previous,own,intermediate,current):
        n=self.lib.context_children(*(s.encode() for s in (fen,previous,own,intermediate,current)),
                                    self.logits,self.weights,self.edges,len(self.edges))
        if n<0:raise ValueError(f"Invalid private parent transition ({n})")
        return [(e.fen.decode(),e.reply.decode(),e.modeled,e.uniform) for e in self.edges[:n]]


def normalized(table):
    total=math.fsum(table.values())
    return {k:v/total for k,v in table.items()} if total else {}


def conditional(model,parents,previous,own,intermediate,current):
    learned=Counter();uniform=Counter();paths=0
    for fen,multiplicity in Counter(parents).items():
        for child,_,p,q in model.children(fen,previous,own,intermediate,current):
            paths+=multiplicity
            learned[child]+=multiplicity*p
            uniform[child]+=multiplicity*q
    return normalized(learned),normalized(uniform),paths


def mixture(native,updated):
    base=normalized(Counter(native))
    if not base or not updated:return base
    result=Counter(base);result.update(updated)
    return normalized(result)


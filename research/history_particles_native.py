"""Opt-in native rules for the exact history sampler; no cross-parent cache.

Full histories, repetition, proposal calls and stochastic operations stay in the
frozen Python sampler. Each native batch is bounded by the legal moves of one
board and at most one recorded own-action extension per child.
"""
from collections import Counter
import ctypes as C
from pathlib import Path

from research.history_particles import HistorySampler


class Facts(C.Structure):
    _fields_=[('fen',C.c_char*256),('white',C.c_char*65),('black',C.c_char*65),
              ('placement',C.c_char*96),('rights',C.c_uint64),
              ('ep',C.c_int),('turn',C.c_int),('terminal',C.c_int)]

    @property
    def key(self):
        return self.placement.decode(),bool(self.turn),self.rights,None if self.ep<0 else self.ep

    def view(self,side):
        return (self.white if side else self.black).decode()


class Child(C.Structure):
    _fields_=[('action',C.c_char*6),('child',Facts),('follow',Facts),('has_follow',C.c_int)]


class NativeRules:
    def __init__(self,library):
        self.lib=C.CDLL(str(Path(library).resolve()))
        for name,typ in [('hpn_facts_size',Facts),('hpn_child_size',Child)]:
            fn=getattr(self.lib,name);fn.restype=C.c_size_t;fn.argtypes=[]
            if fn()!=C.sizeof(typ):raise RuntimeError('Native history ABI mismatch')
        self.lib.hpn_expand.argtypes=[C.c_char_p,C.c_char_p,C.POINTER(Facts),C.POINTER(Child),
                                      C.c_size_t,C.c_char_p,C.c_size_t]
        self.lib.hpn_expand.restype=C.c_int

    def expand(self,fen,recorded_own=''):
        parent=Facts();children=(Child*512)();error=C.create_string_buffer(512)
        count=self.lib.hpn_expand(fen.encode(),recorded_own.encode(),C.byref(parent),children,
                                  len(children),error,len(error))
        if count<0:raise RuntimeError(error.value.decode())
        # ctypes child views retain the bounded backing allocation while pending.
        return parent,{children[i].action.decode():children[i] for i in range(count)}


class NativeHistorySampler(HistorySampler):
    def __init__(self,*args,library,lookahead=True,**kwargs):
        super().__init__(*args,**kwargs)
        self.rules=NativeRules(library)
        self.use_lookahead=lookahead
        self.lookahead_trials=0;self.lookahead_rejections=0;self.native_batches=0

    @staticmethod
    def _terminal(facts,keys):
        return bool(facts.terminal) or Counter(keys)[facts.key]>=3

    def _begin(self):
        parent=self.particles[self.parent_index]
        initial_turn=self.query.initial_fen.split()[1]=='w'
        own=(initial_turn if self.depth%2==0 else not initial_turn)==self.query.side
        future=self.use_lookahead and not own and self.depth+2<len(self.query.observations)
        recorded=self.own[self.depth+2] if future else ''
        facts,children=self.rules.expand(parent.current_fen,recorded);self.native_batches+=1
        legal=() if self._terminal(facts,parent.repetition_keys) or self.weights[self.parent_index]<=0 else tuple(children)
        moves=((self.own[self.depth+1],) if self.own[self.depth+1] in legal else ()) if own else legal
        self.pending=dict(parent=parent,legal_count=len(legal),moves=moves,cursor=0,
                          compatible=[],own=own,children=children,lookahead=future)

    def _trial(self):
        task=self.pending;action=task['moves'][task['cursor']]
        task['cursor']+=1;self.transitions+=1
        edge=task['children'][action];facts=edge.child
        if facts.view(self.query.side)!=self.query.observations[self.depth+1]:return
        keys=task['parent'].repetition_keys+(facts.key,)
        if self.depth+1==len(self.query.observations)-1 and self.query.live_endpoint:
            if self._terminal(facts,keys):return
        if task['lookahead']:
            self.lookahead_trials+=1
            valid=not self._terminal(facts,keys) and bool(edge.has_follow)
            if valid:
                follow=edge.follow
                valid=follow.view(self.query.side)==self.query.observations[self.depth+2]
                needs_live=self.depth+2<len(self.query.observations)-1 or self.query.live_endpoint
                if valid and needs_live:valid=not self._terminal(follow,keys+(follow.key,))
            if not valid:
                self.lookahead_rejections+=1;return
        task['compatible'].append((action,facts.fen.decode(),keys))

    def export(self):
        value=super().export()
        if self.use_lookahead:
            value['lookahead']=dict(trials=self.lookahead_trials,rejected=self.lookahead_rejections,
                maximumObservedPly=len(self.query.observations)-1,targetUnchanged=True,
                exactFutureOwnIntervention=True)
        value['native']=dict(batches=self.native_batches,lookahead=self.use_lookahead,
                             cache=False,maximumChildren=512)
        return value

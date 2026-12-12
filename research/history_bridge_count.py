"""Exact opt-in scalar native potential; no change to history targets or RNG."""
from collections import Counter
import ctypes as C

from research.history_bridge import BridgeHistorySampler, BridgePotential


class Count(C.Structure):
    _fields_=[('placement',C.c_char*96),('rights',C.c_uint64),
              ('ep',C.c_int),('turn',C.c_int),('count',C.c_int)]


class CountPotential(BridgePotential):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        lib=self.rules.lib;lib.hpc_count_size.restype=C.c_size_t
        lib.hpc_count_size.argtypes=[]
        if lib.hpc_count_size()!=C.sizeof(Count):raise RuntimeError('Count ABI mismatch')
        lib.hpc_likelihood.argtypes=[C.c_char_p,C.c_int,C.c_int,C.c_int,
            C.c_char_p,C.c_char_p,C.c_char_p,C.POINTER(Count),C.c_size_t,C.c_char_p,C.c_size_t]
        lib.hpc_likelihood.restype=C.c_double
        self.scalar_calls=0

    def _likelihood(self,fen,keys,depth):
        counter=Counter(keys);counts=(Count*len(counter))()
        for record,((placement,turn,rights,ep),count) in zip(counts,counter.items()):
            record.placement=placement.encode();record.rights=rights
            record.turn=int(turn);record.ep=-1 if ep is None else ep;record.count=count
        own_turn=(fen.split()[1]=='w')==self.query.side
        first=self.own[depth+1] if own_turn else ''
        following=depth+(3 if own_turn else 2)
        follow=self.own[following] if following<=self.end else ''
        observations=''.join(self.query.observations[depth+1:min(depth+3,self.end)+1])
        error=C.create_string_buffer(512);self.scalar_calls+=1
        result=self.rules.lib.hpc_likelihood(fen.encode(),self.query.side,self.end-depth,
            self.query.live_endpoint,first.encode(),follow.encode(),observations.encode(),
            counts,len(counts),error,len(error))
        if result<0:raise RuntimeError(error.value.decode())
        return result


class CountHistorySampler(BridgeHistorySampler):
    def __init__(self,*args,library,mode='off',floor=.01,**kwargs):
        # Inherit the exact scheduling, proposal normalization and twist ratios.
        super().__init__(*args,library=library,mode=mode,floor=floor,**kwargs)
        if mode!='off':self.bridge=CountPotential(self.query,library,floor)

    def export(self):
        out=super().export()
        if self.bridge is not None:
            out['bridge']['scalarCalls']=self.bridge.scalar_calls
        return out

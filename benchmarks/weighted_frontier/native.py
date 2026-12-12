"""Research-only persistent frontier; no actor imports this module."""
import ctypes as C
from benchmarks.weighted_belief.native import Native


class Frontier(Native):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        for name in ('wb_mass_bounds','wb_frontier_stats'):
            fn=getattr(self.lib,name);fn.argtypes=[C.c_void_p];fn.restype=C.c_char_p
        self.lib.wb_raise_capacity.argtypes=[C.c_void_p,C.c_size_t]

    def bounds(self):
        return dict(zip(('current','unresolved','upper','distanceBound'),
                        map(float,self.lib.wb_mass_bounds(self.ptr).decode().split())))

    def frontier_stats(self):
        return dict(zip(('retired','peakStates','retiredDepth','capacityBlocked'),
                        map(int,self.lib.wb_frontier_stats(self.ptr).decode().split())))

    def raise_capacity(self,capacity):
        self.checked(self.lib.wb_raise_capacity(self.ptr,capacity))

    def advance(self,seconds=1.,work=None,schedule=4):
        return super().advance(seconds,work,schedule)

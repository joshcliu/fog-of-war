"""Deadline-driven allocation admission; does not change probability or queues."""
import ctypes as C
import os
import time
from pathlib import Path
from benchmarks.weighted_frontier.histories import NewFrontier


class EndpointFrontier(NewFrontier):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        for name in ('ef_counters','ef_storage','ef_depths'):
            fn=getattr(self.lib,name);fn.argtypes=[C.c_void_p];fn.restype=C.c_char_p
        self.lib.wb_raise_capacity.argtypes=[C.c_void_p,C.c_size_t]

    def current_count(self):
        self.lib.ef_current_count.argtypes=[C.c_void_p];self.lib.ef_current_count.restype=C.c_size_t
        return self.lib.ef_current_count(self.ptr)

    def depths(self):
        rows=self.lib.ef_depths(self.ptr).decode().splitlines()
        return [dict(depth=int(d),nodes=int(n),unresolved=float(m)) for row in rows for d,n,m in [row.split()]]

    def counters(self):
        return dict(zip(('states','capacity','transitions','pending'),map(int,self.lib.ef_counters(self.ptr).decode().split())))

    def storage(self):
        return dict(zip(('nodes','repetitionMaps','menus','indices'),map(int,self.lib.ef_storage(self.ptr).decode().split())))

    def raise_capacity(self,capacity):
        self.checked(self.lib.wb_raise_capacity(self.ptr,capacity))


def memory():
    fields=Path('/proc/self/statm').read_text().split();page=os.sysconf('SC_PAGE_SIZE')
    return dict(virtual=int(fields[0])*page,resident=int(fields[1])*page)


def admission(counters,usage,limit):
    """Reserve twice observed process bytes/state; grow at most 25% at a time.

    This is conservative estimation, not a promise about future allocator cost.
    The independent process address-space limit remains the hard safeguard.
    """
    used=max(usage.values());headroom=max(0,limit-used)
    bytes_per_state=2*max(1,used)/max(1,counters['states'])
    increment=min(max(1,counters['capacity']//4),int(headroom/bytes_per_state))
    return dict(allowed=increment>0,nextCapacity=counters['capacity']+increment,
                currentCapacity=counters['capacity'],liveStates=counters['states'],estimatedBytesPerState=bytes_per_state,
                measured=usage,limitBytes=limit)


def serve(native,deadline,elastic,limit,slice_seconds,schedule=4):
    growth=[];peak=dict(virtual=0,resident=0);stop='deadline';samples=0;started=time.monotonic()
    first=0. if native.current_count() else None
    while time.monotonic()<deadline:
        usage=memory();samples+=1
        peak={k:max(peak[k],usage[k]) for k in peak}
        if not native.pending():stop='complete';break
        if max(usage.values())>=limit:stop='memory_budget';break
        remaining=deadline-time.monotonic()
        if remaining<=0:break
        native.advance(min(slice_seconds,remaining),schedule=schedule)
        if first is None and native.current_count():first=time.monotonic()-started
        if native.frontier_stats()['capacityBlocked']:
            if not elastic:stop='state_capacity';break
            usage=memory();samples+=1;peak={k:max(peak[k],usage[k]) for k in peak}
            request=admission(native.counters(),usage,limit)
            if not request['allowed']:stop='memory_budget';break
            native.raise_capacity(request['nextCapacity']);growth.append(request)
    usage=memory();peak={k:max(peak[k],usage[k]) for k in peak}
    return dict(stop=stop,growth=growth,memoryPeak=peak,memorySamples=samples,
                counters=native.counters(),firstObservedCurrentSeconds=first)

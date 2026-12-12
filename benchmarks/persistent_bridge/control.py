"""Matched-clock exact enumeration plus persistent, weighted completions."""
import ctypes as C
import math
import time
from benchmarks.persistent_bridge.native import Parent, Persistent
from benchmarks.endpoint_first.control import EndpointFrontier, serve, memory
from benchmarks.weighted_belief.projection import Projected


class LiveParent(Parent):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        for name in ('wb_projection','ef_counters','ef_storage','ef_depths'):
            f=getattr(self.lib,name);f.argtypes=[C.c_void_p];f.restype=C.c_char_p

    projection=Projected.projection
    counters=EndpointFrontier.counters
    storage=EndpointFrontier.storage
    current_count=EndpointFrontier.current_count
    depths=EndpointFrontier.depths


class Accumulator:
    """Stable projected importance sums; no state-count or draw-count stop."""
    def __init__(self):
        self.scale=None;self.mass={};self.sum=0.;self.square=0.;self.positive=0;self.zero=0

    def add(self,row,endpoint):
        assert row['targetDepth']==endpoint
        logw=row['globalLogWeight']
        if logw is None:self.zero+=1;return
        assert row['depth']==endpoint and math.isfinite(logw)
        if self.scale is None:self.scale=logw
        elif logw>self.scale:
            ratio=math.exp(self.scale-logw)
            self.mass={k:v*ratio for k,v in self.mass.items()}
            self.sum*=ratio;self.square*=ratio*ratio;self.scale=logw
        w=math.exp(logw-self.scale);key=row['fen']
        self.mass[key]=self.mass.get(key,0.)+w
        self.sum+=w;self.square+=w*w;self.positive+=1

    def stats(self):
        return dict(positive=self.positive,zero=self.zero,logScale=self.scale,
                    sum=self.sum,square=self.square,ess=self.sum*self.sum/self.square if self.square else 0.,
                    distinct=len(self.mass))


def update(n,s,events,endpoint,start,allowance,plan,record_trials=False):
    """All decision work is charged; serialization is the caller's diagnostic job."""
    # Caller supplies only new private observations, never referee positions.
    for event in events:n.append(**event)
    deadline=start+allowance*(1-plan['readoutReserveFraction'])
    exact_deadline=start+allowance*(1-plan['readoutReserveFraction'])*(plan['exactFraction'] if s else 1.)
    service=serve(n,exact_deadline,True,plan['serviceMemoryBytes'],plan['sliceSeconds'],5)
    exact_complete=not n.pending()
    if exact_complete:n.compact()
    accumulator=Accumulator();trials=[];calls=0;max_overrun=0.;stop='exact_complete'
    before=s.state() if s else None;peak=service['memoryPeak'].copy();last_memory=0.
    if s and not exact_complete:
        stop='deadline'
        while time.monotonic()<deadline:
            now=time.monotonic()
            if now-last_memory>=plan['sliceSeconds']:
                used=memory();peak={k:max(peak[k],used[k]) for k in peak};last_memory=now
                if max(used.values())>=plan['serviceMemoryBytes']+plan['memoryOvershootAllowanceBytes']:
                    stop='memory_budget';break
            remaining=deadline-time.monotonic()
            if remaining<=0:break
            requested=min(plan['sliceSeconds'],remaining);began=time.monotonic()
            s.advance(requested);elapsed=time.monotonic()-began;calls+=1
            max_overrun=max(max_overrun,max(0.,elapsed-requested))
            row=s.take()
            if row is not None:
                accumulator.add(row,endpoint)
                if record_trials:trials.append(row)
    # Readout is performed on every actual turn, not only measured queries.
    t=time.monotonic()
    if accumulator.positive:
        boards=accumulator.mass;source='samples'
    else:
        boards=n.projection();source='exact' if exact_complete else 'partial_exact'
    readout=time.monotonic()-t
    stats=n.stats();bounds=n.bounds();depths=n.depths();frontier=n.frontier_stats()
    after=s.state() if s else None
    used=memory();peak={k:max(peak[k],used[k]) for k in peak}
    result=dict(allowance=allowance,current=stats['current'],pending=n.pending(),complete=exact_complete,
        stats=stats,bounds=bounds,depths=depths,frontier=frontier,service=service,source=source,
        sampling=accumulator.stats(),sampleStop=stop,sampleCalls=calls,maxAtomicOverrunSeconds=max_overrun,
        beforeSampler=before,afterSampler=after,memoryPeak=peak,readoutSeconds=readout,
        seconds=time.monotonic()-start)
    if exact_complete and not boards:raise RuntimeError('completed private belief is contradictory')
    return boards,trials,result

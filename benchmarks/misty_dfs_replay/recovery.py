"""Matched persistent recovery arms; only the native continuation policy differs."""
from dataclasses import replace
import hashlib
import time

from benchmarks.misty_deadline_contract.adapter import LedgerEnumerator,Snapshot
from benchmarks.misty_checkpoint_replay.recovery import extend_digest


class DfsLedger(LedgerEnumerator):
    def __init__(self, side, seed, initial_fens, module):
        self.side=side;self.native=module.DepthFirstReplay(initial_fens,side,8192,seed)
        self.events=[];self.digest=hashlib.sha256(b'uci-misty-v5').hexdigest();self.snapshot=None

    def advance(self,end):
        slices=[]
        while not self.native.finished() and self.size<32 and time.monotonic()<end:
            start=time.monotonic();steps=self.native.advance(min(.005,end-start),4096,32)
            slices.append(dict(seconds=time.monotonic()-start,steps=steps))
        stats=self.native.stats()
        self.snapshot=Snapshot(len(self.events),self.digest,stats[2],self.size,'checkpoint-subset')
        return slices

    def validate(self,snapshot):
        if snapshot!=self.snapshot or snapshot.endpoint!=len(self.events) or snapshot.digest!=self.digest or snapshot.generation!=self.native.stats()[2] or snapshot.size!=self.size:
            raise ValueError('stale DFS witness snapshot')


class Recovery:
    def __init__(self,side,seed,kind,module):
        self.side,self.seed,self.kind,self.module=side,seed,kind,module
        self.task=self.origin=None;self.tried=set();self.calls=0;self.ever=False

    def reset_episode(self):
        self.task=self.origin=None;self.tried.clear();self.calls=0;self.ever=False

    def stats(self):
        if self.task is None:return {}
        s=self.task.native.stats()
        if self.kind=='dfs':return dict(pending=s[0],worlds=s[1],transitions=s[3],peakFrames=s[5],drops=0,truncated=False)
        return dict(pending=s[0],worlds=s[1],transitions=s[6],peakFrames=None,
                    drops=self.task.native.scheduling_stats()[2],truncated=s[4])

    def ready(self,main):
        if self.task is None or self.task.snapshot is None or not self.task.size:return False
        if len(self.task.events)!=len(main.events) or self.task.digest!=main.digest:return False
        self.task.validate(self.task.snapshot)
        return True

    def advance(self,main,archive,end):
        start=time.monotonic();resumed=self.task is not None;exhausted=[];origins=[]
        if self.calls>=8 and not self.ever:
            return dict(ready=False,worlds=0,seconds=0.,stopped=True,resumed=False,exhausted=[])
        self.calls+=1
        while time.monotonic()<end:
            if self.task is None:
                eligible=[c for c in reversed(archive.entries) if c.endpoint<len(main.events) and c.endpoint not in self.tried]
                if not eligible:break
                c=eligible[0];digest=hashlib.sha256(b'uci-misty-v5').hexdigest()
                for ev in main.events[:c.endpoint]:digest=extend_digest(digest,ev)
                assert digest==c.digest
                self.origin=c;origins.append(c.endpoint)
                self.task=(DfsLedger(self.side,self.seed ^ c.endpoint,list(c.fens),self.module) if self.kind=='dfs'
                           else LedgerEnumerator(self.side,self.seed ^ c.endpoint,initial_fens=list(c.fens),capacity=8192))
                self.task.events=list(main.events[:c.endpoint]);self.task.digest=c.digest
            while len(self.task.events)<len(main.events) and time.monotonic()<end:
                ev=main.events[len(self.task.events)];self.task.native.append(*ev)
                self.task.events.append(ev);self.task.digest=extend_digest(self.task.digest,ev);self.task.snapshot=None
            if len(self.task.events)!=len(main.events):break
            self.task.advance(min(end,time.monotonic()+.005))
            self.task.snapshot=replace(self.task.snapshot,coverage='checkpoint-subset')
            assert self.task.native.endpoint()==len(main.events)-self.origin.endpoint
            assert self.task.native.audit() if self.kind=='dfs' else self.task.native.audit_queue()
            if self.task.size>=32 or (self.task.size and self.task.native.finished()):break
            if self.task.native.finished() and not self.task.size:
                exhausted.append(dict(origin=self.origin.endpoint,**self.stats()))
                self.tried.add(self.origin.endpoint);self.task=self.origin=None
        ready=self.ready(main);self.ever|=ready
        return dict(ready=ready,worlds=self.task.size if ready else 0,seconds=time.monotonic()-start,
                    resumed=resumed,stopped=False,origins=origins,exhausted=exhausted,
                    origin=self.origin.endpoint if self.origin else None,
                    complete=self.task.native.finished() if self.task else False,
                    work=self.stats(),calls=self.calls)

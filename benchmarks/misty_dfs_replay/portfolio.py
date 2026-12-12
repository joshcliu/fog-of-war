"""Fair checkpoint service without dropping strict replay continuations.

Only one checkpoint's current witnesses are published, never an unweighted
union. Each checkpoint keeps its own exact suspended DFS task and certificate.
"""
from collections import deque
from dataclasses import replace
import hashlib
import time

from benchmarks.misty_checkpoint_replay.recovery import extend_digest
from benchmarks.misty_dfs_replay.recovery import DfsLedger, Recovery as SerialRecovery


class Portfolio:
    def __init__(self, side, seed, module):
        self.side, self.seed, self.module = side, seed, module
        self.reset_episode()

    def reset_episode(self):
        self.tasks = {}; self.queue = deque(); self.known = set(); self.exhausted = set()
        self.calls = 0; self.ever = False; self.task = self.origin = None
        self.preferred = None; self.peak_frames = 0

    @staticmethod
    def current(task, main):
        return task.snapshot is not None and task.size and len(task.events) == len(main.events) and task.digest == main.digest

    def advance(self, main, archive, end):
        start = time.monotonic(); resumed = bool(self.tasks); exhausted = []; starts = []; serviced = []
        if self.calls >= 8 and not self.ever:
            return dict(ready=False, worlds=0, seconds=0., stopped=True, resumed=resumed, exhausted=[])
        self.calls += 1
        checkpoints = {c.endpoint:c for c in archive.entries if c.endpoint < len(main.events)}
        for endpoint in sorted(checkpoints, reverse=True):
            if endpoint not in self.known:
                self.known.add(endpoint); self.queue.append(endpoint)
        # A previously useful belief gets the first small quantum, not the
        # entire allowance. Old unpublished outputs never count as current.
        if self.preferred in self.queue:
            self.queue.remove(self.preferred); self.queue.appendleft(self.preferred)
        self.task = self.origin = None
        while self.queue and time.monotonic() < end:
            endpoint = self.queue.popleft(); checkpoint = checkpoints[endpoint]
            quantum_end = min(end, time.monotonic()+.005)
            task = self.tasks.get(endpoint)
            if task is None:
                digest = hashlib.sha256(b'uci-misty-v5').hexdigest()
                for event in main.events[:endpoint]:digest = extend_digest(digest,event)
                assert digest == checkpoint.digest
                task = DfsLedger(self.side,self.seed ^ endpoint,list(checkpoint.fens),self.module)
                task.events = list(main.events[:endpoint]); task.digest = checkpoint.digest
                self.tasks[endpoint] = task; starts.append(endpoint)
            while len(task.events) < len(main.events) and time.monotonic() < quantum_end:
                event = main.events[len(task.events)]
                task.native.append(*event); task.events.append(event)
                task.digest = extend_digest(task.digest,event); task.snapshot = None
            if len(task.events) == len(main.events):
                task.advance(quantum_end)
                task.snapshot = replace(task.snapshot,coverage='checkpoint-subset')
                assert task.native.endpoint() == len(main.events)-endpoint and task.native.audit()
                task.validate(task.snapshot)
            serviced.append(endpoint)
            self.peak_frames = max(self.peak_frames,sum(t.native.stats()[0] for t in self.tasks.values()))
            assert self.peak_frames <= 32768, 'Aggregate replay frame budget exceeded'
            if len(task.events) == len(main.events) and task.native.finished() and not task.size:
                exhausted.append(dict(origin=endpoint,transitions=task.native.stats()[3],drops=0,truncated=False))
                del self.tasks[endpoint]; self.exhausted.add(endpoint)
                continue
            self.queue.append(endpoint)
            if self.current(task,main) and (self.task is None or task.size > self.task.size):
                self.task,self.origin = task,checkpoint
            if self.current(task,main) and (task.size >= 32 or task.native.finished()):
                self.task,self.origin = task,checkpoint
                break
        ready = self.task is not None and bool(self.current(self.task,main))
        if ready:
            self.task.validate(self.task.snapshot); self.preferred = self.origin.endpoint
        self.ever |= ready
        return dict(ready=ready,worlds=self.task.size if ready else 0,seconds=time.monotonic()-start,
            resumed=resumed,stopped=False,origins=starts,exhausted=exhausted,origin=self.origin.endpoint if ready else None,
            complete=self.task.native.finished() if ready else False,calls=self.calls,
            work=dict(pending=sum(t.native.stats()[0] for t in self.tasks.values()),
                worlds=self.task.size if ready else 0,transitions=sum(t.native.stats()[3] for t in self.tasks.values()),
                peakFrames=self.peak_frames,drops=0,truncated=False),
            serviced=serviced,activeCheckpoints=len(self.tasks),exhaustedCheckpoints=sorted(self.exhausted),
            method='fair checkpoint DFS portfolio')


def Recovery(side, seed, kind, module):
    return Portfolio(side,seed,module) if kind == 'dfs' else SerialRecovery(side,seed,kind,module)

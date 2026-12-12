"""Experimental checkpoint replay; current witnesses only, no board fabrication.

Archive entries originate in the native history-checked main cursor. A recovery
cursor receives the entire already-observed suffix before doing any work. It
therefore need not materialize each intermediate layer. Defaults and production
controllers are untouched. Retention remains approximate, not a posterior.
"""
from dataclasses import dataclass
import hashlib
import json
import random
import time

from benchmarks.misty_deadline_contract.adapter import LedgerEnumerator


def extend_digest(digest, event):
    return hashlib.sha256(bytes.fromhex(digest) + json.dumps(
        event, separators=(',', ':')).encode()).hexdigest()


@dataclass(frozen=True)
class Checkpoint:
    endpoint: int
    digest: str
    fens: tuple
    coverage: str


class Archive:
    def __init__(self, side, seed):
        import chess
        self.side, self.seed = side, seed
        self.entries = [Checkpoint(0, hashlib.sha256(b'uci-misty-v5').hexdigest(),
                                   (chess.STARTING_FEN,), 'exact')]

    def capture(self, main):
        if not main.size or len(main.events) % 4 != (0 if self.side else 1):
            return False
        main.validate(main.snapshot)
        endpoint = len(main.events)
        if any(c.endpoint == endpoint for c in self.entries):
            return False
        fens = main.sample_root_fens(n=1024, rng=random.Random(self.seed ^ endpoint))
        self.entries.append(Checkpoint(endpoint, main.digest, tuple(fens), main.snapshot.coverage))
        self.entries = self.entries[:1] + self.entries[-16:] if len(self.entries) > 17 else self.entries
        return True


class Recovery:
    def __init__(self, side, seed, *, persistent):
        self.side, self.seed, self.persistent = side, seed, persistent
        self.task = None
        self.origin = None
        self.tried = set()
        self.calls = 0
        self.ever_recovered = False
        self.total_starts = 0

    def reset_episode(self):
        self.task = self.origin = None
        self.tried.clear()
        self.calls = 0
        self.ever_recovered = False

    def advance(self, main, archive, end):
        start = time.monotonic()
        if not self.persistent:
            self.task = self.origin = None
            self.tried.clear()
        resumed = self.task is not None
        # At most eight attempts at obtaining a first witness. Once recovered,
        # ordinary updates can continue, still charged to the same time cap.
        if self.calls >= 8 and not self.ever_recovered:
            return dict(seconds=0., ready=False, worlds=0, stopped=True,
                        resumed=False, starts=0, origins=[], copied=0)
        self.calls += 1
        starts, origins, slices = 0, [], 0
        while time.monotonic() < end:
            if self.task is None:
                choices = [c for c in reversed(archive.entries)
                           if c.endpoint < len(main.events) and c.endpoint not in self.tried]
                if not choices:
                    break
                checkpoint = choices[0]
                # A certificate is a private prefix digest, not a truth match.
                digest = hashlib.sha256(b'uci-misty-v5').hexdigest()
                for event in main.events[:checkpoint.endpoint]:
                    digest = extend_digest(digest, event)
                if digest != checkpoint.digest:
                    raise ValueError('Checkpoint belongs to a different private history')
                self.origin = checkpoint
                self.task = LedgerEnumerator(self.side, self.seed ^ checkpoint.endpoint,
                                             initial_fens=list(checkpoint.fens), capacity=8192)
                self.task.events = list(main.events[:checkpoint.endpoint])
                self.task.digest = checkpoint.digest
                starts += 1
                self.total_starts += 1
                origins.append(checkpoint.endpoint)
            # A newer observation invalidates old output before enumeration.
            while len(self.task.events) < len(main.events) and time.monotonic() < end:
                event = main.events[len(self.task.events)]
                self.task.native.append(*event)
                self.task.events.append(event)
                self.task.digest = extend_digest(self.task.digest, event)
                self.task.snapshot = None
            if len(self.task.events) != len(main.events):
                break
            self.task.advance(min(end, time.monotonic()+.005))
            slices += 1
            assert self.task.native.audit_queue()
            assert self.task.native.endpoint() == len(main.events)-self.origin.endpoint
            if self.task.size >= 32 or (self.task.size and self.task.native.finished()):
                self.ever_recovered = True
                break
            if self.task.native.finished() and not self.task.size:
                self.tried.add(self.origin.endpoint)
                self.task = self.origin = None
        ready = self.ready(main)
        if ready:
            self.ever_recovered = True
        return dict(seconds=time.monotonic()-start, ready=ready,
                    worlds=self.task.size if ready else 0, resumed=resumed,
                    starts=starts, origins=origins, slices=slices, stopped=False,
                    copied=len(self.task.events) if self.task else 0,
                    origin=self.origin.endpoint if self.origin else None,
                    calls=self.calls, totalStarts=self.total_starts,
                    truncated=self.task.native.stats()[4] if self.task else None,
                    complete=self.task.native.finished() if self.task else None)

    def ready(self, main):
        task = self.task
        if task is None or task.snapshot is None or not task.size:
            return False
        if len(task.events) != len(main.events) or task.digest != main.digest:
            return False
        task.validate(task.snapshot)
        return True

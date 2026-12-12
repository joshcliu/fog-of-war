"""Experimental decision-only pipe protocol for the two-core supervisor."""
import json
import os
import select
import time

from benchmarks.v6_provisional_search.handoff import Turn


class DecisionPipes:
    """Keep partial lines across turns. The caller owns the worker descriptors."""

    def __init__(self, full, provisional):
        if full == provisional:
            raise ValueError("each worker needs a separate reply pipe")
        self.sources = {full: "full", provisional: "provisional"}
        self.buffers = {fd: bytearray() for fd in self.sources}
        self.failures = {}

    def _retire(self, fd, reason):
        self.failures[self.sources.pop(fd)] = reason
        del self.buffers[fd]

    def _drain_once(self, fd, handoff):
        # Only read an fd reported ready. A partial helper reply must never
        # block receipt of the primary reply on its own descriptor.
        data = os.read(fd, 4096)
        if not data:
            self._retire(fd, "partial frame at EOF" if self.buffers[fd] else "worker EOF")
            return
        buffer = self.buffers[fd]
        buffer.extend(data)
        while b"\n" in buffer:
            line, _, rest = buffer.partition(b"\n")
            buffer[:] = rest
            if len(line) > 1024:
                self._retire(fd, "oversize decision frame")
                return
            try:
                turn, digest, move = json.loads(line)
                if type(turn) is not int or not isinstance(digest, str) or not isinstance(move, str):
                    raise ValueError("invalid decision fields")
            except (ValueError, TypeError, UnicodeError):
                self._retire(fd, "invalid decision frame")
                return
            handoff.receive(Turn(turn, digest), self.sources[fd], move, time.monotonic())
            if handoff.committed is not None:
                return
        if len(buffer) > 1024:
            self._retire(fd, "oversize partial decision frame")

    def choose(self, handoff):
        while True:
            now = time.monotonic()
            chosen = handoff.tick(now)
            if chosen is not None:
                return chosen
            # No new request can be issued until this turn has committed.
            # Drain the full worker first if both completed together.
            ready, _, _ = select.select(list(self.sources), [], [], handoff.deadline - now)
            for fd in ready:
                self._drain_once(fd, handoff)
                if handoff.committed is not None:
                    return handoff.committed

"""Reuse one Stockfish process for independent, sequential private-observation solves."""
from contextlib import contextmanager


class IndependentLeafSessions:
    def __init__(self, evaluator):
        if not evaluator.use_lean or evaluator.threads != 1:
            raise ValueError("requires the single-thread synchronous Stockfish client")
        self.evaluator = evaluator
        self.started = False
        self.active = False

    @contextmanager
    def session(self):
        if self.active:
            raise RuntimeError("overlapping solves must own separate workers")
        self.active = True
        try:
            if self.started:
                engine = self.evaluator._engine
                engine._set_multipv(1)
                engine._send("ucinewgame")
                engine._send("isready")
                engine._wait("readyok")
                self.evaluator._children_cache.clear()
                self.evaluator._eval_cache.clear()
            self.started = True
            yield self.evaluator
        finally:
            self.active = False

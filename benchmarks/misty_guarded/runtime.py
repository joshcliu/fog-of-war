"""Opt-in deadline hooks copied into the isolated upstream build as fow_bounded.

No hooks are active outside a Turn. Native calls are bounded by tree size;
their residual latency is a measured gate, not assumed preemption.
"""
from contextlib import contextmanager
from dataclasses import dataclass
from functools import wraps
import os
import select
import time


class BudgetExpired(RuntimeError):
    pass


CURRENT = None
STARTUP_STAGE = lambda name: None
MAX_TREE_NODES = 8192
MAX_HISTORY = 4096


@dataclass
class Turn:
    deadline: float
    search_deadline: float
    endpoint: int
    digest: str
    phase: str = 'search'
    solution: object = None
    interrupted: bool = False
    commits: object = None
    guards: object = None
    guard_active: bool = False

    def __enter__(self):
        global CURRENT
        if CURRENT is not None:
            raise RuntimeError('nested bounded turn')
        self.commits = []
        self.guards = []
        CURRENT = self
        return self

    def __exit__(self, *_):
        global CURRENT
        CURRENT = None


def limit():
    if CURRENT is None:
        return None
    return CURRENT.search_deadline if CURRENT.phase == 'search' else CURRENT.deadline


def check():
    end = limit()
    if end is not None and time.monotonic() >= end:
        raise BudgetExpired('whole-turn ' + CURRENT.phase + ' deadline')


def active():
    return CURRENT is not None


def guard_check():
    # A separate reserve leaves time for royal capture, legal masking, policy
    # post-hooks and publication. Search has its own earlier deadline.
    if CURRENT is not None and CURRENT.guard_active:
        if time.monotonic() >= CURRENT.deadline - .01:
            raise BudgetExpired('commit guard deadline')


def guard_iter(values):
    for value in values:
        guard_check()
        yield value


def bounded_guard(fn):
    """Publish a complete guard or keep its input move; never partial risks.

    The two patched guards mutate only local data and engine RNG. An interrupted
    guard restores RNG as well as its input move. Earlier completed stages stay
    intact. This does not certify the retained move as guard-safe.
    """
    @wraps(fn)
    def call(engine, move, *args, **kwargs):
        if CURRENT is None:
            return fn(engine, move, *args, **kwargs)
        turn = CURRENT
        if turn.guard_active:
            raise RuntimeError('nested commit guard')
        state = engine.rng.getstate()
        start = time.monotonic()
        turn.guard_active = True
        result = move
        completed = False
        try:
            guard_check()
            result = fn(engine, move, *args, **kwargs)
            guard_check()
            completed = True
        except BudgetExpired:
            engine.rng.setstate(state)
            result = move
        finally:
            turn.guard_active = False
            turn.guards.append(dict(name=fn.__name__, completed=completed,
                input=move.uci(), output=result.uci(), seconds=time.monotonic()-start))
        return result
    return call


def commit_stage(name, move):
    if CURRENT is not None:
        CURRENT.commits.append((name, move.uci()))
        check()


def checkpoint(solution):
    if CURRENT is not None:
        # The ongoing solver may keep appending; never alias its mutable history.
        from dataclasses import replace
        CURRENT.solution = replace(solution, strategy_at_root=dict(solution.strategy_at_root),
            action_values_at_root=dict(solution.action_values_at_root),
            strategy_history_at_root=[dict(x) for x in solution.strategy_history_at_root],
            root_ids=list(solution.root_ids))


def bounded_solve(fn):
    def call(*args, **kwargs):
        if CURRENT is None:
            return fn(*args, **kwargs)
        CURRENT.solution = None
        try:
            return fn(*args, **kwargs)
        except BudgetExpired:
            CURRENT.interrupted = True
            if CURRENT.solution is None:
                raise
            return CURRENT.solution
        finally:
            CURRENT.phase = 'commit'
    return call


class EqProxy:
    """Bounds each native call's input tree; keeps native solver arithmetic intact."""
    def __init__(self, engine):
        self.engine = engine

    def __getattr__(self, name):
        attr = getattr(self.engine, name)
        if not callable(attr):
            return attr
        def call(*a, **kw):
            check()
            if CURRENT is not None and name in ('expand_node', 'add_root_from_fen'):
                nodes = self.engine.tree_kluss_sizes()[0]
                # At most 256 chess pseudo-legal successors, checked in diagnostics.
                if nodes + (256 if name == 'expand_node' else 1) > MAX_TREE_NODES:
                    raise BudgetExpired('bounded tree capacity')
            result = attr(*a, **kw)
            check()
            return result
        return call


def wrap_eq(engine):
    return EqProxy(engine) if CURRENT is not None and not isinstance(engine, EqProxy) else engine


class DeadlineReader:
    """Bounded UCI line reader. Incomplete/stalled evaluations never become values."""
    def __init__(self, stream, process):
        self.stream, self.process = stream, process
        self.buffer = bytearray()
        self.operation_end = time.monotonic() + 4.0  # startup handshake upper bound

    def arm(self, seconds):
        self.operation_end = time.monotonic() + seconds

    def __iter__(self):
        return self

    def __next__(self):
        while b'\n' not in self.buffer:
            end = self.operation_end
            if limit() is not None:
                end = min(end, limit())
            remaining = end - time.monotonic()
            if remaining <= 0 or not select.select([self.stream.fileno()], [], [], max(0., remaining))[0]:
                # Kill only a stuck evaluator, never the belief/solver process.
                # No restart loop and no heuristic leaf inserted into this solve.
                self.process.kill()
                raise BudgetExpired('Stockfish response deadline')
            data = os.read(self.stream.fileno(), 65536)
            if not data:
                raise StopIteration
            self.buffer.extend(data)
            if len(self.buffer) > 262144:
                self.process.kill()
                raise RuntimeError('unbounded Stockfish line')
        line, _, rest = self.buffer.partition(b'\n')
        self.buffer = bytearray(rest)
        return line.decode('utf-8', errors='strict') + '\n'

    def close(self):
        self.stream.close()


def budget(clock, increment):
    available = max(0., clock - min(.25, .10 * clock))
    target = min(5., .8 * increment + max(0., clock - 10.) / 50.)
    return min(available, target)

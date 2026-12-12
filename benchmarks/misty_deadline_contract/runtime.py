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
ENABLE_KING_GUARD = False
ENABLE_DEADLINE_CONTRACT = False
INITIALIZATION_END = None


def prepare_king_guard(engine, values):
    """Compute a complete independent risk table before expensive material SEE.

    Uses the original whole-turn deadline, at most 20 ms inside the native scan,
    and a separate RNG. No partial table or zero-supported action can redirect.
    """
    if not ENABLE_KING_GUARD or CURRENT is None or CURRENT.legal_moves is None:
        return
    import math
    import random
    import fow_rust
    start=time.monotonic()
    turn=CURRENT
    turn.king_guard=dict(completed=False,changed=False,reason='not enough reserve')
    if not values or limit()-start<=.012:
        return
    engine.enumerator.validate(engine.enumerator.snapshot)
    fens=engine.enumerator.sample_root_fens(n=min(1000,engine.enumerator.size),
        rng=random.Random(0x4b494e47))
    legal=turn.legal_moves
    allowance=min(.020,max(0.,turn.deadline-time.monotonic()-.010))
    counts=fow_rust.king_risk_counts(fens,
        [(move.from_square,move.to_square,move.promotion or 0) for move in legal],
        engine.perspective,allowance)
    if counts is None or time.monotonic()>=turn.deadline-.010:
        turn.king_guard.update(reason='scan deadline',worlds=len(fens),seconds=time.monotonic()-start)
        return
    import chess
    king=chess.Board(fens[0]).king(engine.perspective) if fens else None
    canonical={}
    for move,value in values.items():
        # Upstream can encode castling as king-to-rook; MIT uses c/g files.
        home=0 if engine.perspective else 56
        if move not in legal and move.from_square==king==home+4 and move.to_square in (home,home+7):
            move=chess.Move(home+4,home+(2 if move.to_square==home else 6))
        if move in legal and math.isfinite(value):
            canonical[move.uci()]=max(canonical.get(move.uci(),-float('inf')),float(value))
    turn.king_guard.update(completed=True,reason='complete independent sample',worlds=len(fens),
        seconds=time.monotonic()-start,counts={move.uci():list(value) for move,value in zip(legal,counts)},
        values=canonical,endpoint=turn.endpoint,digest=turn.digest)


def finish_king_guard(move):
    """Final conservative override; all ordinary policy/guard stages run first.

    Preserve the original move unless it has positive sampled immediate king
    risk and a zero-risk alternative is within the existing 0.2 value band of
    the best legal search value. Never treat sampled safety as certainty.
    """
    if not ENABLE_KING_GUARD or CURRENT is None or not CURRENT.king_guard:
        return move
    guard=CURRENT.king_guard
    if not guard.get('completed'):
        return move
    if guard['endpoint']!=CURRENT.endpoint or guard['digest']!=CURRENT.digest:
        raise ValueError('stale king-risk table')
    key=move.uci();counts=guard['counts'];values=guard['values'];n=guard['worlds']
    guard.update(input=key,output=key)
    if not n or key not in counts or counts[key][0]!=n or counts[key][1]==0 or key not in values:
        return move
    best=max(values.values())
    candidates=[m for m in CURRENT.legal_moves if m.uci() in values
        and best-values[m.uci()]<=.2 and counts.get(m.uci())==[n,0]]
    if not candidates:
        return move
    result=min(candidates,key=lambda m:(-values[m.uci()],m.uci()))
    guard.update(changed=True,output=result.uci(),reason='value-comparable zero-risk escape')
    return result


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
    legal_moves: object = None
    king_guard: object = None
    completed_move: object = None
    enumerator: object = None
    private_king: object = None
    perspective: object = None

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
        if completed:
            remember_move(result, fn.__name__)
        return result
    return call


def commit_stage(name, move):
    if CURRENT is not None:
        CURRENT.commits.append((name, move.uci()))
        remember_move(move, name)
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
        self.operation_end = (INITIALIZATION_END if ENABLE_DEADLINE_CONTRACT
            and CURRENT is None and INITIALIZATION_END is not None
            else time.monotonic() + 4.0)  # whole initialization allowance, never a new move allowance
        self.search_active = False
        self.pending = False
        self.draining = False
        self.stops = 0
        self.drains = 0
        self.hard_kills = 0

    def arm(self, seconds):
        self.operation_end = time.monotonic() + seconds

    def __iter__(self):
        return self

    def _expire(self):
        # A normal caller deadline is not an engine failure. Stop the old
        # search without consuming its partial scores; drain bestmove before
        # any later position/options/go command.
        caller = limit()
        if caller is not None and time.monotonic() >= caller:
            if self.search_active and not self.pending:
                fd = self.process.stdin.fileno()
                blocking = os.get_blocking(fd)
                try:
                    os.set_blocking(fd, False)
                    if os.write(fd, b'stop\n') != 5:
                        raise OSError('incomplete UCI stop')
                except OSError:
                    self.process.kill(); self.hard_kills += 1
                    raise BudgetExpired('Stockfish stop write failed')
                finally:
                    os.set_blocking(fd, blocking)
                self.pending = True
                self.search_active = False
                self.stops += 1
                raise BudgetExpired('Stockfish turn deadline; stop requested')
            if self.pending:
                raise BudgetExpired('Stockfish drain deferred to next turn')
        # A per-operation timeout, handshake timeout or stalled drain is still
        # a hard failure. No fabricated value is allowed into the leaf cache.
        self.process.kill(); self.hard_kills += 1
        raise BudgetExpired('Stockfish response deadline')

    def prepare_request(self):
        check()
        if not self.pending:
            return
        self.draining = True
        self.operation_end = time.monotonic() + .05
        try:
            while self.pending:
                next(self)  # discard every old info line, through bestmove
            self.drains += 1
        finally:
            self.draining = False
        check()

    def __next__(self):
        while True:
            end = self.operation_end
            if limit() is not None:
                end = min(end, limit())
            remaining = end - time.monotonic()
            if remaining <= 0:
                self._expire()
            if b'\n' in self.buffer:
                break
            if not select.select([self.stream.fileno()], [], [], remaining)[0]:
                self._expire()
            data = os.read(self.stream.fileno(), 65536)
            if not data:
                raise StopIteration
            self.buffer.extend(data)
            if len(self.buffer) > 262144:
                self.process.kill()
                raise RuntimeError('unbounded Stockfish line')
        line, _, rest = self.buffer.partition(b'\n')
        self.buffer = bytearray(rest)
        if line.startswith(b'bestmove'):
            self.pending = False
            self.search_active = False
        return line.decode('utf-8', errors='strict') + '\n'

    def close(self):
        self.stream.close()


def bounded_uci_request(fn):
    """Isolate cancelled UCI responses from every future leaf request."""
    @wraps(fn)
    def call(client, *args, **kwargs):
        reader = client.p.stdout
        reader.prepare_request()
        reader.search_active = True
        try:
            return fn(client, *args, **kwargs)
        finally:
            reader.search_active = False
    return call


def budget(clock, increment):
    available = max(0., clock - min(.25, .10 * clock))
    target = min(5., .8 * increment + max(0., clock - 10.) / 50.)
    return min(available, target)


@dataclass(frozen=True)
class CompletedMove:
    snapshot: object
    move: object
    stage: str


def remember_move(move, stage):
    """Keep only a completed, currently legal action from this turn's snapshot."""
    if not ENABLE_DEADLINE_CONTRACT or CURRENT is None or CURRENT.enumerator is None:
        return
    turn = CURRENT
    enum = turn.enumerator
    snapshot = enum.snapshot
    enum.validate(snapshot)
    if snapshot.endpoint != turn.endpoint or snapshot.digest != turn.digest:
        raise ValueError('completed move belongs to stale private history')
    if move not in turn.legal_moves:
        import chess
        home = 0 if turn.perspective else 56
        if move.from_square == turn.private_king == home+4 and move.to_square in (home,home+7):
            move = chess.Move(home+4,home+(2 if move.to_square==home else 6))
    if move in turn.legal_moves:
        turn.completed_move = CompletedMove(snapshot, move, stage)


def retained_move():
    """No search or risk recomputation after expiry; validate the saved action."""
    if not ENABLE_DEADLINE_CONTRACT or CURRENT is None or CURRENT.completed_move is None:
        return None
    turn = CURRENT
    saved = turn.completed_move
    turn.enumerator.validate(saved.snapshot)
    if saved.snapshot.endpoint != turn.endpoint or saved.snapshot.digest != turn.digest:
        raise ValueError('stale retained move')
    if saved.move not in turn.legal_moves:
        raise ValueError('retained move is not privately legal')
    # This only consumes an already-complete risk table, never recomputes one.
    return finish_king_guard(saved.move)

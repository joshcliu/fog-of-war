"""Opt-in, one-turn forecast reuse; no native tree or blueprint-value carry.

Snapshots are published only at completed solver checkpoints. Reused roots are
model proposals, not posterior samples or a reconstruction of the full belief.
The main enumerator and all guard sampling stay unchanged.
"""
from contextlib import contextmanager
from dataclasses import dataclass
import hashlib
import math
import random
import time

from benchmarks.misty_blueprint_summary.summary import canonical_move, position_key
from benchmarks.misty_idle_budget.policy import Controller as Parent


class ExportExpired(Exception):
    pass


@dataclass(frozen=True)
class Path:
    root: str
    reply: str
    fen: str
    mass: float


@dataclass(frozen=True)
class Forecast:
    prefix: tuple
    action: str
    iterations: int
    paths: tuple


def capture(native, solution, rules, side, prefix, check):
    """Copy one action's entire expanded reply frontier, or publish nothing."""
    import chess
    if not solution.strategy_at_root or not solution.root_ids:
        return None
    action = min(solution.strategy_at_root,
                 key=lambda m: (-solution.strategy_at_root[m], m.uci()))
    action = canonical_move(action, chess.Board(native.node_fen(solution.root_ids[0])))
    paths = []
    for root in solution.root_ids:
        check()
        root_fen = native.node_fen(root)
        board = chess.Board(root_fen)
        assert board.turn == side
        children = native.node_children(root)
        if not children:
            continue
        matching = [node for key, node in zip(*children, strict=True)
                    if canonical_move(rules.decode_action_key(key), board) == action]
        assert len(matching) <= 1
        if not matching:
            continue
        reply = matching[0]
        children = native.node_children(reply)
        if not children or not children[0]:
            continue
        keys, nodes = children
        probabilities = native.current_strategy(native.node_infoset(reply), keys)
        assert len(probabilities) == len(keys)
        assert all(math.isfinite(p) and p >= 0 for p in probabilities)
        assert abs(sum(probabilities)-1) <= 1e-8
        for key, node, probability in zip(keys, nodes, probabilities, strict=True):
            check()
            if len(paths) >= 1024:
                raise ExportExpired('forecast path cap')
            fen = native.node_fen(node)
            assert fen.split()[1] == ('w' if side else 'b')
            paths.append(Path(root_fen, rules.decode_action_key(key).uci(), fen,
                              probability/len(solution.root_ids)))
    check()
    return Forecast(prefix, action.uci(), solution.iterations, tuple(paths))


def compatible(forecast, events, side, legal, check):
    """Both intervening observations and actual own action bind the forecast."""
    import chess
    from referee import FowBoard, fow_moves, observation
    if (forecast is None or len(events) != len(forecast.prefix)+2
            or tuple(events[:len(forecast.prefix)]) != forecast.prefix):
        return {}, 'absent or stale forecast'
    own_event, opp_event = events[-2:]
    if own_event[0] != forecast.action or opp_event[0] is not None:
        return {}, 'actual own action differs'
    own = chess.Move.from_uci(forecast.action)
    weights = {}
    for path in forecast.paths:
        check()
        # Zero model mass is not treated as impossible by the main belief.
        # It contributes no proposal mass to this half-root mixture.
        if path.mass <= 0:
            continue
        board = FowBoard(path.root)
        assert observation(board, side) == forecast.prefix[-1][1]
        assert own in fow_moves(board)
        board.push(own)
        if observation(board, side) != own_event[1]:
            continue
        reply = canonical_move(chess.Move.from_uci(path.reply), board)
        assert reply in fow_moves(board)
        board.push(reply)
        assert position_key(board.fen(en_passant='xfen')) == position_key(path.fen)
        if observation(board, side) != opp_event[1]:
            continue
        assert board.turn == side
        assert tuple(sorted(m.uci() for m in fow_moves(board))) == legal
        key = position_key(path.fen)
        weights[key] = weights.get(key, 0.)+path.mass
    check()
    return weights, 'complete private-history filter'


def mix(fresh, weights, rng):
    """Keep the first sixteen uniform draws; draw up to sixteen proposals."""
    if len(fresh) != 32:
        return list(fresh), []
    assert len(set(fresh)) == 32
    selected = list(fresh[:16])
    available = {fen: mass for fen, mass in sorted(weights.items())
                 if mass > 0 and fen not in selected}
    carried = []
    while available and len(carried) < 16:
        keys = list(available)
        fen = rng.choices(keys, weights=[available[k] for k in keys], k=1)[0]
        carried.append(fen)
        del available[fen]
    selected.extend(carried)
    for fen in fresh[16:]:
        if len(selected) == 32:
            break
        if fen not in selected:
            selected.append(fen)
    assert len(selected) == len(set(selected)) == 32
    assert selected[:16] == fresh[:16]
    return selected, carried


@contextmanager
def hooks(controller, report, *, apply):
    import fow_bounded as runtime
    engine = controller.strategy._engine
    original_choose, original_checkpoint = engine.choose_move, runtime.checkpoint
    had_choose, saved_choose = 'choose_move' in vars(engine), vars(engine).get('choose_move')
    old_forecast = controller.forecast
    controller.forecast = None  # An old forecast can be consumed only once.
    spent = 0.
    next_capture = 32

    def operation(fn):
        nonlocal spent
        start = time.monotonic()
        deadline = start+max(0., .025-spent)
        def check():
            runtime.check()
            if time.monotonic() >= deadline:
                raise ExportExpired('shared 25ms overhead allowance')
        try:
            return fn(check)
        finally:
            spent += time.monotonic()-start
            report['overheadSeconds'] = spent

    def checkpoint(solution):
        nonlocal next_capture
        # Retain the parent's completed policy even if forecast export expires.
        original_checkpoint(solution)
        if solution.iterations < next_capture or spent >= .025:
            return
        next_capture *= 2
        try:
            from fow_chess.rules import ChessRules
            snapshot = operation(lambda check: capture(engine._eq_engine, solution,
                ChessRules(), controller.history.side, tuple(controller.reuse_events), check))
            if snapshot is not None:
                controller.forecast = snapshot
                report['captures'].append(dict(iterations=solution.iterations,
                    paths=len(snapshot.paths), action=snapshot.action))
        except (ExportExpired, runtime.BudgetExpired) as exc:
            report['captureStops'].append(str(exc))

    def choose(*args, **kwargs):
        enum = engine.enumerator
        original_sample = enum.sample_root_fens
        had_sample, saved_sample = 'sample_root_fens' in vars(enum), vars(enum).get('sample_root_fens')
        armed = True
        def sample(*, n, rng, **kw):
            nonlocal armed
            fresh = original_sample(n=n, rng=rng, **kw)
            if not armed:
                return fresh
            armed = False
            report['freshRoots'] = fresh
            if n != 32 or len(fresh) != 32:
                report['reason'] = 'fewer than32fresh roots'
                return fresh
            turn = runtime.CURRENT
            assert turn is not None and turn.enumerator is enum
            snapshot = enum.snapshot
            enum.validate(snapshot)
            assert snapshot.endpoint == turn.endpoint and snapshot.digest == turn.digest
            legal = tuple(sorted(m.uci() for m in turn.legal_moves))
            try:
                def propose(check):
                    weights, reason = compatible(old_forecast, controller.reuse_events,
                        controller.history.side, legal, check)
                    key = repr((controller.reuse_seed, tuple(controller.reuse_events))).encode()
                    draws = random.Random(int.from_bytes(hashlib.sha256(key).digest(), 'big'))
                    proposed, carried = mix(fresh, weights, draws)
                    check()
                    return proposed, carried, weights, reason
                proposed, carried, weights, reason = operation(propose)
                enum.validate(snapshot)
                report.update(reason=reason, compatibleStates=len(weights), carried=carried,
                    proposedRoots=proposed, applied=bool(apply and carried))
                return proposed if apply else fresh
            except ExportExpired as exc:
                report['reason'] = str(exc)
                return fresh
        enum.sample_root_fens = sample
        try:
            return original_choose(*args, **kwargs)
        finally:
            if had_sample: enum.sample_root_fens = saved_sample
            else: del enum.sample_root_fens
    engine.choose_move, runtime.checkpoint = choose, checkpoint
    try:
        yield
    finally:
        runtime.checkpoint = original_checkpoint
        if had_choose: engine.choose_move = saved_choose
        else: del engine.choose_move


class Controller(Parent):
    def __init__(self, side, seed, stage=None, *, root_reuse=False, observe_reuse=False):
        super().__init__(side, seed, stage)
        self.root_reuse, self.observe_reuse = root_reuse, observe_reuse
        self.reuse_seed, self.reuse_events, self.forecast = seed, [], None

    def accept(self, observations):
        if not (self.root_reuse or self.observe_reuse):
            return super().accept(observations)
        for text in observations:
            own = self.own.uci() if self.own is not None else None
            super().accept([text])
            self.reuse_events.append((own, text))

    def play(self, observations, clock, increment, fixed_iterations=None):
        if not (self.root_reuse or self.observe_reuse):
            return super().play(observations, clock, increment, fixed_iterations)
        report = dict(captures=[], captureStops=[], overheadSeconds=0., applied=False)
        with hooks(self, report, apply=self.root_reuse):
            move, row = super().play(observations, clock, increment, fixed_iterations)
        row['rootReuse'] = report
        # Guards may override the checkpoint action; such a forecast is refused.
        if self.forecast is not None and self.forecast.action != move.uci():
            self.forecast = None
            report['discardedAfterGuard'] = True
        return move, row

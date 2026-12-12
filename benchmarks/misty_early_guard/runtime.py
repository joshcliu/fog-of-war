"""Opt-in early king-risk scan; never changes frozen runtime files.

Only complete tables for the exact current ledger snapshot may be reused. Search
values still arrive from the completed search; an early table has no values and
therefore cannot itself authorize a move override.
"""
from contextlib import contextmanager
from copy import deepcopy
import math
import time


def canonical_values(engine, values, legal, private_king):
    import chess
    canonical = {}
    home = 0 if engine.perspective else 56
    for move, value in values.items():
        if move not in legal and move.from_square == private_king == home+4 and move.to_square in (home, home+7):
            move = chess.Move(home+4, home+(2 if move.to_square == home else 6))
        if move in legal and math.isfinite(value):
            canonical[move.uci()] = max(canonical.get(move.uci(), -float('inf')), float(value))
    return canonical


@contextmanager
def early_guard(runtime, strategy, enabled=False):
    """Wrap one controller call; default off and exception paths restore hooks."""
    if not enabled:
        yield
        return
    original_prepare, original_pick = runtime.prepare_king_guard, strategy.pick_move
    # Restore the descriptor, not a new instance-bound alias, on exit.
    had_pick = 'pick_move' in vars(strategy)
    saved_pick = vars(strategy).get('pick_move')
    engine = strategy._engine

    def prepare(target_engine, values):
        turn = runtime.CURRENT
        cached = getattr(turn, 'early_king_table', None) if turn is not None else None
        if cached is None:
            return original_prepare(target_engine, values)
        assert target_engine is engine, 'Early king table belongs to another engine'
        snapshot, legal, table = cached
        target_engine.enumerator.validate(snapshot)
        assert tuple(turn.legal_moves) == legal, 'Changed legal set after early scan'
        assert table['endpoint'] == turn.endpoint and table['digest'] == turn.digest
        turn.king_guard = deepcopy(table)
        turn.king_guard['values'] = canonical_values(target_engine, values, legal, turn.private_king)
        turn.king_guard['computedBeforeSearch'] = True

    def pick(view):
        turn = runtime.CURRENT
        assert turn is not None and turn.enumerator is engine.enumerator
        snapshot = engine.enumerator.snapshot
        engine.enumerator.validate(snapshot)
        assert snapshot.endpoint == turn.endpoint and snapshot.digest == turn.digest
        legal = tuple(turn.legal_moves)
        original_prepare(engine, {move: 0.0 for move in legal})
        if turn.king_guard and turn.king_guard.get('completed'):
            engine.enumerator.validate(snapshot)
            table = deepcopy(turn.king_guard)
            table['values'] = {}  # Zero placeholder values may never escape.
            table['computedBeforeSearch'] = True
            turn.early_king_table = (snapshot, legal, table)
            turn.king_guard = deepcopy(table)
        # The precomputation is charged to the existing absolute search deadline.
        strategy.set_time_budget(max(0.0, turn.search_deadline-time.monotonic()))
        result = original_pick(view)
        if strategy.last_policy_action and strategy.last_policy_action.endswith(':pre'):
            # Frozen pre-search book decisions have no king-guard contract.
            turn.king_guard = None
            turn.early_king_table = None
        return result

    runtime.prepare_king_guard, strategy.pick_move = prepare, pick
    try:
        yield
    finally:
        runtime.prepare_king_guard = original_prepare
        if had_pick:
            strategy.pick_move = saved_pick
        else:
            del strategy.pick_move

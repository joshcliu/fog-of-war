"""Opt-in per-turn reuse of completed static-exchange evaluations.

No installed engine or launcher imports this module. The diagnostic context
retains the exact frozen SEE recurrence and restores it on every exit path.
"""
from contextlib import contextmanager

_ACTIVE = set()


def position_key(board):
    # The recurrence reads pieces, side to move and attacks, then pushes moves.
    # Include EP, castling and promotion metadata as conservative distinctions.
    # Draw clocks/history are not inputs to this material-only recurrence.
    return (board.pawns, board.knights, board.bishops, board.rooks,
            board.queens, board.kings, board.occupied_co[0], board.occupied_co[1],
            board.promoted, board.turn, board.ep_square, board.castling_rights)


@contextmanager
def memoize_see(module, runtime, *, enabled=False, capacity=8192):
    if not enabled:
        yield None
        return
    if capacity < 1:
        raise ValueError('Positive cache capacity required')
    if module in _ACTIVE:
        raise RuntimeError('Nested SEE memoization')
    original = module._see_gain
    cache = {}; current_turn = None
    stats = dict(hits=0, misses=0, inserts=0, peakEntries=0, turns=0)

    def cached(board, target):
        nonlocal current_turn
        turn = runtime.CURRENT
        if turn is None:
            return original(board, target)
        # Even a cache hit must respect the existing cancellation deadline.
        runtime.guard_check()
        if turn is not current_turn:
            cache.clear(); current_turn = turn; stats['turns'] += 1
        key = (position_key(board), int(target))
        if key in cache:
            stats['hits'] += 1
            return cache[key]
        stats['misses'] += 1
        value = original(board, target)
        # A thrown exception (including cancellation) never publishes a value.
        if len(cache) < capacity:
            cache[key] = value; stats['inserts'] += 1
            stats['peakEntries'] = max(stats['peakEntries'], len(cache))
        return value

    _ACTIVE.add(module)
    module._see_gain = cached
    try:
        yield stats
    finally:
        module._see_gain = original
        _ACTIVE.remove(module)
        cache.clear()

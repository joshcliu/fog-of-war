"""Opt-in final king-survival priority using an already complete private risk table.

No additional worlds, evaluator calls, sampling, or deadline allowance. A zero
count means safety in this sample only. The 1/20 trigger is the existing upstream
hard king threshold, not a fitted parameter.
"""
from contextlib import contextmanager
import math


def select(move, legal, guard, endpoint, digest):
    key = move.uci()
    note = dict(input=key, output=key, changed=False, threshold=[1, 20],
                reason='no complete current risk table')
    if not guard or not guard.get('completed'):
        return move, note
    if guard['endpoint'] != endpoint or guard['digest'] != digest:
        raise ValueError('stale king-risk table')
    n, counts, values = guard['worlds'], guard['counts'], guard['values']
    risk = counts.get(key)
    if (move not in legal or not isinstance(n, int) or n <= 0 or not risk
            or risk[0] != n or not 0 <= risk[1] <= n
            or key not in values or not math.isfinite(values[key])):
        note['reason'] = 'unsupported current move'
        return move, note
    note.update(inputRisk=list(risk), inputValue=values[key],
                reason='below existing hard king threshold')
    if 20 * risk[1] < n:
        return move, note
    safe = [m for m in legal if counts.get(m.uci()) == [n, 0]
            and m.uci() in values and math.isfinite(values[m.uci()])]
    if not safe:
        note['reason'] = 'no fully supported zero-risk alternative'
        return move, note
    result = min(safe, key=lambda m: (-values[m.uci()], m.uci()))
    note.update(output=result.uci(), changed=result != move,
                outputRisk=list(counts[result.uci()]), outputValue=values[result.uci()],
                reason='king survival before material value')
    return result, note


@contextmanager
def installed(runtime, enabled=False):
    """Wrap both ordinary publication and the parent's retained-move path."""
    if not enabled:
        yield
        return
    original = runtime.finish_king_guard

    def finish(move):
        ordinary = original(move)
        turn = runtime.CURRENT
        if not runtime.ENABLE_KING_GUARD or turn is None:
            return ordinary
        result, note = select(ordinary, turn.legal_moves, turn.king_guard,
                              turn.endpoint, turn.digest)
        if turn.king_guard:
            turn.king_guard['royalPriority'] = note
            if note['changed']:
                turn.king_guard.update(changed=True, output=result.uci(),
                                       reason=note['reason'])
        return result

    runtime.finish_king_guard = finish
    try:
        yield
    finally:
        runtime.finish_king_guard = original

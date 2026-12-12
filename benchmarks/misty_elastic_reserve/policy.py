"""Isolated experiment: leave 350ms, instead of 1s, after empty-belief work.

The unchanged Idle Budget loop still stops at the first current board, at a
completed empty enumeration, or at its deadline. No new worlds or policies are
invented. The single-controller process restores the parent constant on exit.
"""
from contextlib import contextmanager
from benchmarks.misty_catastrophe_shortcircuit.policy import Controller as Parent

SEARCH_RESERVE = .35


@contextmanager
def elastic_reserve():
    from benchmarks.misty_idle_budget import policy
    previous = policy.SEARCH_RESERVE_SECONDS
    if previous != 1.:
        raise RuntimeError('Concurrent or nested reserve override')
    policy.SEARCH_RESERVE_SECONDS = SEARCH_RESERVE
    try:
        yield
    finally:
        policy.SEARCH_RESERVE_SECONDS = previous


class Controller(Parent):
    def play(self, *args, **kwargs):
        with elastic_reserve():
            move, row = super().play(*args, **kwargs)
        row['elasticReserve'] = dict(enabled=True, searchReserveSeconds=SEARCH_RESERVE,
                                    totalTurnBudgetUnchanged=True)
        return move, row

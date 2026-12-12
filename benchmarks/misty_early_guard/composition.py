"""Compose the independently checked scan schedule with either fallback policy.

No belief, emergency scoring or frozen controller source is patched. Explicitly
disabled instances call the original controller without installing any hook.
"""
from functools import lru_cache
from benchmarks.misty_early_guard.runtime import early_guard


@lru_cache(maxsize=2)
def controller_type(family):
    if family == 'shield':
        from benchmarks.misty_king_shield.controller import Controller as Parent
    elif family == 'captor':
        from benchmarks.misty_hidden_captor.controller import Controller as Parent
    else:
        raise ValueError('Unknown fallback family')

    class Scheduled(Parent):
        def __init__(self, *args, early_king_guard=False, **kwargs):
            super().__init__(*args, **kwargs)
            self.early_king_guard = early_king_guard

        def play(self, observations, clock, increment, fixed_iterations=None):
            if not self.early_king_guard:
                return super().play(observations, clock, increment, fixed_iterations)
            import fow_bounded as runtime
            with early_guard(runtime, self.strategy, enabled=True):
                return super().play(observations, clock, increment, fixed_iterations)
    return Scheduled

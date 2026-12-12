"""Frozen v5 with one instance-local, default-off material-prune correction."""
from types import MethodType
from benchmarks.misty_catastrophe_shortcircuit.policy import Controller as Parent


class Controller(Parent):
    def __init__(self, side, seed, stage=None, *, enabled=False):
        self.monotonic_guard = enabled
        super().__init__(side, seed, stage, catastrophe_shortcircuit=True)
        if enabled:
            from fow_chess import engine_v2
            from benchmarks.guard_monotonic.patch import make_guard
            engine = self.strategy._engine
            engine._catastrophe_prune = MethodType(make_guard(engine_v2, enabled=True), engine)

    def play(self, observations, clock, increment, fixed_iterations=None):
        move, row = super().play(observations, clock, increment, fixed_iterations)
        row['monotonicMaterialGuard'] = dict(enabled=self.monotonic_guard,
            rule='replacement king fraction <= input on the same evaluated sample',
            searchChanged=False, timingChanged=False, beliefChanged=False)
        return move, row

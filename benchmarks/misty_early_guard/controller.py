"""Isolated scheduling repair on the frozen idle-budget controller."""
from benchmarks.misty_idle_budget.policy import Controller as Parent
from benchmarks.misty_early_guard.runtime import early_guard


class Controller(Parent):
    def __init__(self, *args, early_king_guard=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.early_king_guard = early_king_guard

    def play(self, observations, clock, increment, fixed_iterations=None):
        import fow_bounded as runtime
        with early_guard(runtime, self.strategy, enabled=self.early_king_guard):
            return super().play(observations, clock, increment, fixed_iterations)

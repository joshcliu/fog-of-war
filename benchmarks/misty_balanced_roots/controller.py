"""Separate experimental child; no early-guard or emergency feature stacking."""
from benchmarks.misty_idle_budget.policy import Controller as Parent
from benchmarks.misty_balanced_roots.runtime import balanced_roots


class Controller(Parent):
    def __init__(self, side, seed, stage=None, *, balanced_search_roots=False):
        super().__init__(side, seed, stage)
        self.balanced_search_roots = balanced_search_roots
        self.sampling_seed = seed

    def play(self, observations, clock, increment, fixed_iterations=None):
        if not self.balanced_search_roots:
            return super().play(observations, clock, increment, fixed_iterations)
        import fow_bounded as runtime
        report = []
        with balanced_roots(runtime, self.strategy, self.sampling_seed, enabled=True, report=report):
            move, row = super().play(observations, clock, increment, fixed_iterations)
        row['balancedRoots'] = report
        return move, row

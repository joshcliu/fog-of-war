"""Single-engine controlled-growth configuration; no timing/belief changes."""
from benchmarks.misty_idle_budget.policy import Controller as ParentController
from benchmarks.misty_issue_combination.controlled_growth import configure_engine, EXPANSION_CAP


class Controller(ParentController):
    def __init__(self, side, seed, stage=None):
        super().__init__(side, seed, stage)
        import fow_bounded as runtime
        try:
            strategy = self.strategy
            if (strategy._expansion_budget, strategy._kluss_soft) != (2000, None):
                raise ValueError('Unexpected strategy expansion configuration')
            self.growth_configuration = configure_engine(strategy._engine, runtime, enabled=True)
            # A later explicit strategy reset must construct the same arm.
            strategy._expansion_budget = EXPANSION_CAP
            strategy._kluss_soft = True
        except BaseException:
            self.close()
            raise

    def play(self, *args, **kwargs):
        move, row = super().play(*args, **kwargs)
        row['controlledGrowth'] = dict(self.growth_configuration)
        return move, row

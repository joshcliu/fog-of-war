"""Clock-only timing profiles on the frozen Idle Budget controller."""
import math
from benchmarks.misty_idle_budget.policy import Controller as Parent

SCALES = {'conservative': .4, 'moderate': .8, 'aggressive': 1.2}


def allowance(clock, increment, profile):
    if not math.isfinite(clock) or not math.isfinite(increment) or clock < 0 or increment < 0:
        raise ValueError('Clock and increment must be finite and nonnegative')
    scale = SCALES[profile]
    available = max(0., clock-min(.25, .1*clock))
    original_target = min(5., .8*increment+max(0., clock-10.)/50.)
    # In 180+2 games this gives a one-second floor, except near flag fall.
    # The floor scales with increment for separately declared short-clock tests.
    target = min(5.*scale, max(.5*increment, scale*original_target))
    return min(available, target)


class Controller(Parent):
    def __init__(self, side, seed, stage=None, timing_profile=None):
        if timing_profile not in (None, *SCALES):
            raise ValueError('Unknown timing profile')
        self.timing_profile = timing_profile
        super().__init__(side, seed, stage)

    def play(self, observations, clock, increment, fixed_iterations=None):
        if self.timing_profile is None:
            return super().play(observations, clock, increment, fixed_iterations)
        import fow_bounded as runtime
        original = runtime.budget
        profile = self.timing_profile
        # Both IdleBudget's continuation allowance and the underlying controller
        # read the same scoped function. Wire clocks are never substituted.
        runtime.budget = lambda c, i: allowance(c, i, profile)
        try:
            move, row = super().play(observations, clock, increment, fixed_iterations)
            row['timingProfile'] = dict(name=profile, scale=SCALES[profile],
                originalBudgetSeconds=original(clock, increment),
                targetBudgetSeconds=allowance(clock, increment, profile),
                source='remaining clock and increment only')
            return move, row
        finally:
            runtime.budget = original

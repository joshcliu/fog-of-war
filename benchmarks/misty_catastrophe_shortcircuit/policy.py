"""Instance-local catastrophe shortcut; the frozen controller remains intact."""
from types import MethodType

from benchmarks.misty_idle_budget.policy import Controller as Parent


class Controller(Parent):
    def __init__(self, side, seed, stage=None, catastrophe_shortcircuit=False):
        self.catastrophe_shortcircuit = catastrophe_shortcircuit
        super().__init__(side, seed, stage)
        if catastrophe_shortcircuit:
            from fow_chess import engine_v2
            from benchmarks.misty_catastrophe_shortcircuit.patch import make_shortcircuit
            engine = self.strategy._engine
            assert '_catastrophe_prune' not in vars(engine)
            engine._catastrophe_prune = MethodType(make_shortcircuit(engine_v2), engine)

    def play(self, observations, clock, increment, fixed_iterations=None):
        move, row = super().play(observations, clock, increment, fixed_iterations)
        if self.catastrophe_shortcircuit:
            row['catastropheShortcircuit'] = dict(enabled=True)
        return move, row

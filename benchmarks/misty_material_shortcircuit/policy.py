"""Instance-local material shortcut; the frozen controller remains intact."""
from types import MethodType

from benchmarks.misty_idle_budget.policy import Controller as Parent


class Controller(Parent):
    def __init__(self, side, seed, stage=None, material_shortcircuit=False):
        self.material_shortcircuit = material_shortcircuit
        super().__init__(side, seed, stage)
        if material_shortcircuit:
            from fow_chess import engine_v2
            from benchmarks.misty_material_shortcircuit.patch import make_shortcircuit
            engine = self.strategy._engine
            assert '_commit_material_check' not in vars(engine)
            engine._commit_material_check = MethodType(make_shortcircuit(engine_v2), engine)

    def play(self, observations, clock, increment, fixed_iterations=None):
        move, row = super().play(observations, clock, increment, fixed_iterations)
        if self.material_shortcircuit:
            row['materialShortcircuit'] = dict(enabled=True)
        return move, row

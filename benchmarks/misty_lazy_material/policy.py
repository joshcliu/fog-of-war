"""Per-instance optional guard scheduling; Idle Budget remains unchanged."""
from types import MethodType
from benchmarks.misty_idle_budget.policy import Controller as Parent


class Controller(Parent):
    def __init__(self, side, seed, stage=None, lazy_material=False):
        self.lazy_material = lazy_material
        super().__init__(side, seed, stage)
        if lazy_material:
            from fow_chess import engine_v2
            from benchmarks.misty_lazy_material.patch import make_lazy
            engine = self.strategy._engine
            assert '_commit_material_check' not in vars(engine)
            # Instance-only binding: other engines and default-off callers retain
            # their exact frozen method, including on exceptions or shutdown.
            engine._commit_material_check = MethodType(make_lazy(engine_v2), engine)

    def play(self, observations, clock, increment, fixed_iterations=None):
        move, row = super().play(observations, clock, increment, fixed_iterations)
        if self.lazy_material:
            row['lazyMaterial'] = dict(enabled=True, delta='defer SEE until material risk is needed')
        return move, row

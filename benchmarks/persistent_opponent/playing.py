"""Enable the two opponent types only for this research checkpoint."""
def install():
    from benchmarks.misty_catastrophe_shortcircuit import policy
    from fow_rust import EqEngine

    class PersistentOpponent(policy.Controller):
        def __init__(self, *args, **kwargs):
            EqEngine.enable_root_opponent_type()
            super().__init__(*args, **kwargs)

        def play(self, *args, **kwargs):
            before = EqEngine.root_opponent_type_passes()
            move, row = super().play(*args, **kwargs)
            row["persistentOpponent"] = {"strategicPrior":.5,"fixedPrior":.5,
                                         "passes":EqEngine.root_opponent_type_passes()-before}
            return move, row

    policy.Controller = PersistentOpponent

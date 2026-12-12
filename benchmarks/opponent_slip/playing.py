"""Enable opponent slips in the opt-in package; retain native work counts per move."""
def install():
    from benchmarks.misty_catastrophe_shortcircuit import policy
    parent = policy.Controller

    class OpponentSlipController(parent):
        def __init__(self,*args,**kwargs):
            super().__init__(*args,**kwargs)
            from fow_rust import EqEngine
            EqEngine.enable_opponent_slip()
            self.slip_changed = EqEngine.opponent_slip_changed_sets

        def play(self,*args,**kwargs):
            before = self.slip_changed()
            move, row = super().play(*args,**kwargs)
            row["opponentSlip"] = {"uniformProbability": 0.125,
                                   "changedSetVisits": self.slip_changed() - before}
            return move,row

    policy.Controller = OpponentSlipController

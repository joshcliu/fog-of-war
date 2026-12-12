"""Unvalidated B and AB controller wiring, kept separate from running A games."""
from benchmarks.misty_idle_budget.policy import Controller as IdleController
from benchmarks.misty_issue_combination.policy import Controller as GrowthController
from benchmarks.misty_tactical_refresh import runtime as refresh


class RefreshMixin:
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        import fow_bounded as bounded
        try:
            if not hasattr(bounded,'ISSUE16_TACTICAL_REFRESH') or bounded.ISSUE16_TACTICAL_REFRESH:
                raise ValueError('Missing or already-active tactical overlay')
            if bounded.CURRENT is not None:raise ValueError('Configure before turns')
            bounded.ISSUE16_TACTICAL_REFRESH=True
        except BaseException:
            self.close();raise

    def play(self,*args,**kwargs):
        refresh.new_turn()
        move,row=super().play(*args,**kwargs)
        row['tacticalRefresh']=refresh.report()
        return move,row


class Controller(RefreshMixin,IdleController):pass
class CombinedController(RefreshMixin,GrowthController):pass

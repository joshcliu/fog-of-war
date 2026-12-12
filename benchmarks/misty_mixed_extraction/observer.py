"""Observe final root-game state and root support; never choose another move."""
from contextlib import contextmanager
from unittest.mock import patch


@contextmanager
def observe(enabled):
    rows=[]
    if not enabled:
        yield rows
        return
    from fow_chess import engine_v2
    from fow_chess.cfr import gt_cfr
    import fow_bounded as runtime
    from benchmarks.misty_mixed_extraction.proposal import propose
    parent=gt_cfr.ResolveGadget;solve=engine_v2.solve_multiroot_rust_tree;wrap=runtime.wrap_eq
    gadgets=[];engines=[]
    class Observed(parent):
        def __init__(self,*args,**kwargs):
            super().__init__(*args,**kwargs);gadgets.append(self)
    def capture(engine):
        result=wrap(engine);engines.append(result.engine if isinstance(result,runtime.EqProxy) else result)
        return result
    def inspect(*args,**kwargs):
        before_g=len(gadgets);before_e=len(engines)
        kwargs['record_strategy_history']=True
        solution=solve(*args,**kwargs)
        assert len(gadgets)==before_g+1 and len(engines)==before_e+1
        g=gadgets[-1]
        engine=engines[-1];perspective=kwargs['rules'].is_first_player(kwargs['perspective'])
        final=[-v for v in engine.root_node_values(solution.root_ids,perspective)]
        last={m.uci():p for m,p in solution.strategy_at_root.items()}
        history=[{m.uci():p for m,p in s.items()} for s in solution.strategy_history_at_root]
        proposal=propose(last,history,solution.t_half,g.follow_probs(),g._gift,final)
        rows.append(dict(rootPolicy=last,strategyHistory=history,tHalf=solution.t_half,
            follow=g.follow_probs(),alternateOpponentValues=g._gift,finalOpponentValues=final,
            proposal=proposal,iterations=solution.iterations,rootIds=solution.root_ids,
            decisionChanged=False,safetyCertificate=False))
        return solution
    with patch.object(gt_cfr,'ResolveGadget',Observed),patch.object(runtime,'wrap_eq',capture),patch.object(engine_v2,'solve_multiroot_rust_tree',inspect):
        yield rows

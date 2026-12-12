"""Opt-in expansion of certified draw replies after a valid policy is saved."""
import time
import chess

from benchmarks.misty_repetition.controller import Controller as DrawController
from benchmarks.misty_repetition.indexed_reply import bound


class Controller(DrawController):
    def _prefill(self, eng, roots, evaluator, perspective, rules, persp_white):
        import fow_bounded as runtime
        from fow_chess.cfr import gt_cfr
        h=self.draw_history
        if h.current is None or h.committed is not None or max(h.counts.values(),default=0)<2:
            return []
        runtime.check()
        assert runtime.CURRENT.solution is not None, 'No completed policy before prefill'
        if len(roots)!=1 or self.draw_context is None or self.draw_context.eng is not eng:
            raise ValueError('Certified singleton requires one current search tree')
        start=time.monotonic();self.draw_prefill.update(attempted=True)
        proof=bound(h,deadline=min(runtime.CURRENT.search_deadline,start+.010))
        self.draw_prefill['proofSeconds']=time.monotonic()-start
        self.draw_prefill['proofCompleted']=proof['completed']
        if not proof['completed']:return []
        actions=sorted(a for a,p in proof['actions'].items() if p['reply'] is not None)
        self.draw_prefill['availableActions']=actions
        keys,children=eng.node_children(roots[0]);by_key=dict(zip(keys,children))
        added=expanded=0
        for action in actions[:4]:
            if runtime.CURRENT.search_deadline-time.monotonic()<.05:
                self.draw_prefill['budgetStopped']=True;break
            cid=by_key[gt_cfr._mk(chess.Move.from_uci(action))]
            if eng.node_is_terminal(cid) or eng.node_children(cid)[1]:continue
            before=len(self.draw_context.marked)
            added+=gt_cfr._rust_expand_and_seed(eng,cid,evaluator,perspective,rules,persp_white)
            expanded+=1
            self.draw_prefill['expandedActions'].append(action)
            self.draw_prefill['newDrawNodes']+=len(self.draw_context.marked)-before
        self.draw_prefill.update(completed=True,addedNodes=added,expansions=expanded,
                                seconds=time.monotonic()-start)
        return [(0,added,expanded)] if expanded else []

    def play(self,*args,**kwargs):
        if not self.certified_draws:return super().play(*args,**kwargs)
        from fow_chess.cfr import gt_cfr
        if gt_cfr._CERTIFIED_DRAW_PREFILL is not None:raise ValueError('Nested draw prefill')
        self.draw_prefill=dict(attempted=False,completed=False,availableActions=[],
            expandedActions=[],newDrawNodes=0,budgetStopped=False,maxActions=4,
            afterCheckpointIteration=1,proofBudgetSeconds=.010)
        gt_cfr._CERTIFIED_DRAW_PREFILL=self._prefill
        try:
            move,row=super().play(*args,**kwargs)
            row['drawPrefill']=dict(self.draw_prefill)
            return move,row
        finally:gt_cfr._CERTIFIED_DRAW_PREFILL=None

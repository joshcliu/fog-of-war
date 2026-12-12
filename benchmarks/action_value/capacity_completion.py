"""Distinguish a valid bounded-tree endpoint from incomplete diagnostic work."""
from contextlib import contextmanager
import math

@contextmanager
def record_stops(runtime):
    """Observe exception construction; preserve the original exception and flow."""
    original=runtime.BudgetExpired.__init__;stops=[]
    def observe(exc,*args,**kwargs):
        original(exc,*args,**kwargs)
        if runtime.CURRENT is not None:
            stops.append(dict(message=str(exc),phase=runtime.CURRENT.phase))
    runtime.BudgetExpired.__init__=observe
    try:yield stops
    finally:runtime.BudgetExpired.__init__=original

def classify(row,stops,live_sizes,requested=128,tree_limit=8192):
    assert requested==128 and tree_limit==8192
    assert row['source'] in ('search','book','emergency') and row['error'] is None and not row['guards']
    assert row['budgetSeconds']==20. and math.isfinite(row['decisionSeconds']) and 0<=row['decisionSeconds']<=20.15
    assert row['enumerationComplete']
    assert all(row['uci'][k]==0 for k in ('restarts','stops','drains','hardKills')) and not row['uci']['pending']
    count=row['iterations'];assert type(count) is int
    if stops:
        assert stops==[dict(message='bounded tree capacity',phase='search')]
        assert row['source']=='search' and row['searchInterrupted'] and row['completedPolicyRetained']
        assert row['currentWorlds']>0 and 0<count<requested
        assert live_sizes and len(live_sizes)==2
        nodes=live_sizes[0];assert type(nodes) is int and 0<=row['treeNodes']<=nodes<=tree_limit<nodes+256
        reason='tree_capacity'
    else:
        assert not row['searchInterrupted']
        if row['source']=='search':assert count==requested and row['currentWorlds']>0;reason='iterations'
        else:
            assert count==0;reason=row['source']
            if reason=='emergency':assert row['currentWorlds']==0
    return dict(requestedIterations=requested,completedIterations=count,stop=reason,
        interruptions=list(stops),liveTreeSizes=live_sizes,treeLimit=tree_limit)

"""Read-only objective snapshots attached to exact completed-search checkpoints."""
from contextlib import contextmanager
import math
import os
import time
from unittest.mock import patch


def matrix_snapshot(engine, gadget, solution, rules, perspective):
    ids=list(solution.root_ids);keys=sorted(solution.strategy_at_root, key=lambda a:a.uci())
    assert ids and keys
    before=engine.tree_kluss_sizes()
    native=engine.root_child_values(ids,perspective)
    values=engine.root_node_values(ids,perspective)
    policy=[solution.strategy_at_root[a] for a in keys]
    assert all(math.isfinite(p) and p>=0 for p in policy) and abs(sum(policy)-1)<1e-8
    rows=[]
    for rid,children,value in zip(ids,native,values,strict=True):
        decoded={rules.decode_action_key(k):v for k,v in children}
        if engine.node_is_terminal(rid):
            assert not children
            row=[value]*len(keys)
        else:
            assert set(decoded)==set(keys), 'Root action sets disagree'
            row=[decoded[a] for a in keys]
        assert all(math.isfinite(v) for v in row)
        assert abs(sum(p*v for p,v in zip(policy,row,strict=True))-value)<1e-8, 'Snapshot policy/value mismatch'
        rows.append(row)
    assert before==engine.tree_kluss_sizes()
    assert len(gadget._gift)==len(ids) and all(math.isfinite(v) for v in gadget._gift)
    return dict(iterations=solution.iterations,treeNodes=solution.total_tree_nodes,
        actions=[a.uci() for a in keys],policy=policy,ourActionValues=rows,ourWorldValues=values,
        opponentAlternateValues=list(gadget._gift),alpha=list(gadget._alpha),follow=gadget.follow_probs(),
        rootIds=ids,nativeSizes=list(before),stateUnchanged=True,refereeTruthIncluded=False)


@contextmanager
def observe(enabled):
    trace=dict(enabled=enabled,readouts=0,readoutSeconds=0.,maxReadoutSeconds=0.,first=None,last=None,
        returnedIterations=None,blueprint=None,completeCheckpoint=True,decisionChanged=False)
    if not enabled:
        yield trace
        return
    import fow_bounded as runtime
    from fow_chess import engine_v2
    from fow_chess.cfr import gt_cfr
    parent=gt_cfr.ResolveGadget;wrap=runtime.wrap_eq;solve=engine_v2.solve_multiroot_rust_tree
    checkpoint=runtime.checkpoint;gadgets=[];engines=[];context={}
    class Gadget(parent):
        def __init__(self,*a,**kw):
            super().__init__(*a,**kw);gadgets.append(self)
    def wrapped(engine):
        result=wrap(engine);engines.append(result.engine if isinstance(result,runtime.EqProxy) else result)
        return result
    def capture(solution):
        start=time.monotonic()
        assert len(gadgets)==len(engines)==1
        row=matrix_snapshot(engines[-1],gadgets[-1],solution,context['rules'],context['perspective'])
        duration=time.monotonic()-start
        trace['readouts']+=1;trace['readoutSeconds']+=duration
        trace['maxReadoutSeconds']=max(trace['maxReadoutSeconds'],duration)
        # This diagnostic overhead is charged; do not extend a search deadline.
        assert duration<.1 and trace['readoutSeconds']<1., 'Diagnostic readout limit exceeded'
        if trace['first'] is None:trace['first']=row
        trace['last']=row
    def saved(solution):
        checkpoint(solution)
        capture(solution)
    def inspected(*a,**kw):
        context.update(rules=kw['rules'],perspective=kw['rules'].is_first_player(kw['perspective']))
        bp=kw['gadget_blueprint']
        trace['blueprint']=dict(kind=type(bp).__name__,previousValue=getattr(bp,'_prev_value',None),
            carriedValueCount=len(getattr(bp,'_vals',{})),c1Enabled=getattr(bp,'_c1',None),
            severityBoost=float(os.environ.get('FOW_GADGET_SEVERITY_BOOST','0')))
        result=solve(*a,**kw)
        trace['returnedIterations']=result.iterations
        if runtime.CURRENT is None or not runtime.CURRENT.interrupted:
            capture(result)
        assert trace['last'] is not None and trace['last']['iterations']==result.iterations
        assert dict(zip(trace['last']['actions'],trace['last']['policy']))=={m.uci():p for m,p in result.strategy_at_root.items()}
        return result
    with patch.object(gt_cfr,'ResolveGadget',Gadget),patch.object(runtime,'wrap_eq',wrapped),\
         patch.object(runtime,'checkpoint',saved),patch.object(engine_v2,'solve_multiroot_rust_tree',inspected):
        yield trace

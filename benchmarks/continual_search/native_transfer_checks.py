"""Read-only paired boundary oracle and timing, outside the bot decision clock."""
import math
import statistics
import time

from research.continual_search import native_transfer, entry_model
from benchmarks.continual_search.native_probe_v7 import fingerprint


def compare(left, right):
    assert left[:3] == right[:3], 'Boundary roots/counts/expanded analysis changed'
    a, b = left[3], right[3]
    assert a['side'] == b['side'] and a['unsupportedRoots'] == b['unsupportedRoots']
    assert len(a['groups']) == len(b['groups'])
    errors = []
    for x, y in zip(a['groups'], b['groups']):
        for k in ('information','roots','supported','origin'):
            assert x[k] == y[k], (k,x[k],y[k])
        for k in ('counterfactualMass','opponentSequenceReach','opponentExitValue'):
            if x[k] is None or y[k] is None:
                assert x[k] == y[k]
            else:
                assert math.isclose(x[k],y[k],rel_tol=2e-10,abs_tol=2e-10), (k,x[k],y[k])
                errors.append(abs(x[k]-y[k]))
        if x['conditionalChance'] is None or y['conditionalChance'] is None:
            assert x['conditionalChance'] == y['conditionalChance']
        else:
            assert len(x['conditionalChance']) == len(y['conditionalChance'])
            for u,v in zip(x['conditionalChance'],y['conditionalChance']):
                assert math.isclose(u,v,rel_tol=2e-10,abs_tol=2e-10)
                errors.append(abs(u-v))
    return max(errors,default=0.)


def audit(old, current, side, repeats=3):
    before=fingerprint(old.engine,old.roots,side)
    timings={'native':[],'reference':[]};max_error=0.
    for i in range(repeats):
        values={}
        for mode in (('native','reference') if i%2==0 else ('reference','native')):
            start=time.monotonic();values[mode]=getattr(native_transfer,mode)(old,current,side)
            timings[mode].append(time.monotonic()-start)
        max_error=max(max_error,compare(values['native'],values['reference']))
    assert before==fingerprint(old.engine,old.roots,side), 'Boundary changed source state'
    return dict(passed=True,sourceNodes=old.engine.memory_stats()['n_nodes'],currentRoots=len(current),
                retainedRoots=len(values['native'][0]),retainedNodes=values['native'][1],
                retainedExpanded=values['native'][2],maxError=max_error,seconds=timings,
                nativeMedian=statistics.median(timings['native']),
                referenceMedian=statistics.median(timings['reference']),unchanged=True)


def contracts(seed):
    from referee import FowBoard
    from fow_chess.rules import ChessRules
    from research.continual_search.session_native import Session, State
    rules=ChessRules();rows=[];rejected=0
    class Material:
        def evaluate_children(self,board,side):return {}
    for side in (True,False):
        session=Session(side,seed+len(rows));session.report={'expansions':0}
        board=FowBoard()
        if not side:board.push_uci('c2c4')
        engine=session._new_engine();root=engine.add_informed_root(board.fen(),None,85799000+len(rows))
        session._expand(engine,root,Material(),rules)
        child=engine.node_children(root)[1][0];session._expand(engine,child,Material(),rules)
        current=[engine.node_children(child)[1][0]]
        for reach in (0.,.4,1.):
            entry=entry_model.Entry(.7,1. if side else reach,reach if side else 1.,
                () if side else (('g','x'),),(('g','x'),) if side else ())
            old=State(engine,[root],[root],{root:entry},'',f'fixture-{side}',0.)
            rows.append(audit(old,current,side,repeats=1))
        before=fingerprint(engine,[root],side)
        args=([root],current,side,[1.],[1.],[1.],[1])
        bad=[([],current,side,[],[],[],[]),([root,root],current,side,[.5,.5],[1.,1.],[1.,1.],[1,1]),
             ([root],[root],side,[1.],[1.],[1.],[1]),([root],current*2,side,[1.],[1.],[1.],[1]),
             ([root],current,side,[-1.],[1.],[1.],[1]),([root],current,side,[1.],[float('nan')],[1.],[1]),
             ([root],current,side,[1.],[1.],[1.],[])]
        for values in bad:
            try:engine.continual_boundary(*values)
            except ValueError:rejected+=1
            else:raise AssertionError('Invalid native boundary accepted')
            assert fingerprint(engine,[root],side)==before
    return dict(passed=True,bothColors=True,comparisons=rows,transactionalRejections=rejected)

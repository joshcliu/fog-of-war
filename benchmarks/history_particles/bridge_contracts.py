"""Exact small-history target checks before archived development queries."""
from collections import Counter,defaultdict
import math
import chess
from benchmarks.history_particles.contracts import record,complete,semantic
from benchmarks.history_particles.bridge_review import PythonBridge,audit,FowBoard,position_key
from research.history_particles import Query
from research.history_particles_native import NativeHistorySampler
from research.history_bridge import BridgeHistorySampler,BridgePotential


def exact(private,initial,library):
    checker=PythonBridge(private); query=Query.from_public_fixture(private,initial)
    native=BridgePotential(query,library); b=FowBoard(initial)
    endpoints=defaultdict(float); corrected=defaultdict(float); paths=0; nodes=0
    root=native.value(query.initial_fen,(position_key(b),),0)
    def visit(board,keys,depth,p,q,twist_product):
        nonlocal paths,nodes
        nodes+=1; assert nodes<50000
        counts=Counter(keys); phi=checker.value(board,counts,depth)
        assert abs(phi-native.value(board.fen(en_passant='fen',promoted=True),keys,depth))<1e-12
        if depth==checker.end:
            paths+=1; assert phi==1.
            assert abs(twist_product-1/root)<1e-9
            key=board.fen(en_passant='fen',promoted=True)
            endpoints[key]+=p; corrected[key]+=q*(p/q)*twist_product
            return
        legal,choices=checker.choices(board,counts,depth)
        values=[checker.value(child,cc,depth+1) for _,child,cc in choices]
        for (_,child,_),value in zip(choices,values):
            prior=1. if board.turn==checker.side else 1/len(legal)
            proposal=1. if board.turn==checker.side else value/sum(values)
            visit(child,keys+(position_key(child),),depth+1,p*prior,q*proposal,twist_product*value/phi)
    visit(b,(position_key(b),),0,1.,1.,1.)
    assert paths>0
    a=sum(endpoints.values()); z=sum(corrected.values())
    error=max(abs(v/a-corrected[k]/z) for k,v in endpoints.items())
    assert error<1e-12
    return dict(paths=paths,nodes=nodes,endpoints=len(endpoints),normalizedPosteriorError=error)


def run(seed,library):
    fixtures=[
        (chess.STARTING_FEN,False,['a2a3']),
        (chess.STARTING_FEN,True,['a2a3','b8c6','a3a4','c6b8']),
        (chess.STARTING_FEN,True,['e2e4','a7a6','e4e5','d7d5','e5d6']),
        ('4k3/8/8/8/8/8/5r2/R3K2R w KQ - 0 1',True,['e1g1']),
        ('4k3/P7/8/8/8/8/8/4K3 w - - 0 1',False,['a7a8n'])]
    rows=[]
    for index,(initial,side,actions) in enumerate(fixtures):
        private=record(actions,side,initial); query=Query.from_public_fixture(private,initial)
        baseline=NativeHistorySampler(query,32,seed+index,library=library)
        disabled=BridgeHistorySampler(query,32,seed+index,library=library)
        while baseline.state=='running':
            baseline.advance(60.,17); disabled.advance(60.,17)
            assert semantic(baseline.export())==semantic(disabled.export())
        exact_result=exact(private,initial,library)
        for mode in ('proposal','twisted'):
            for resample in (False,True):
                one=BridgeHistorySampler(query,32,seed+index,library=library,mode=mode,resample=resample)
                result=complete(one); checked=audit(private,result,initial)
                two=BridgeHistorySampler(query,32,seed+index,library=library,mode=mode,resample=resample)
                before=semantic(two.export()); two.advance(0.); assert before==semantic(two.export())
                interrupted=complete(two,7); assert semantic(result)==semantic(interrupted)
                rows.append(dict(fixture=index,mode=mode,resampled=resample,**checked))
        rows.append(dict(fixture=index,exact=exact_result))
    return dict(passed=True,rows=rows,disabledIntermediateParity=True,resumption=True,
        unchangedEndpointTarget=True,independentPythonPotential=True,
        hypotheticalStatesOnly=True,training=False,playingGames=0)

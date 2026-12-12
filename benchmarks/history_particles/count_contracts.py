"""Differential contracts for scalar counting, including repetition boundaries."""
from collections import Counter
import chess
from benchmarks.history_particles.contracts import record, complete
from benchmarks.history_particles.bridge_review import PythonBridge, audit, FowBoard, position_key
from research.history_particles import Query
from research.history_bridge import BridgePotential, BridgeHistorySampler
from research.history_bridge_count import CountPotential, CountHistorySampler


def semantic(value):
    out={k:v for k,v in value.items() if k!='elapsed'}
    if 'bridge' in out:
        out['bridge']={k:v for k,v in out['bridge'].items() if k not in ('nativeBatches','scalarCalls')}
    return out


def run(seed,library):
    fixtures=[
        (chess.STARTING_FEN,['a2a3','b8c6','a3a4','c6b8']),
        (chess.STARTING_FEN,['e2e4','a7a6','e4e5','d7d5','e5d6']),
        ('4k3/8/8/8/8/8/5r2/R3K2R w KQ - 0 1',['e1g1']),
        ('4k3/8/8/8/8/8/8/R~3K2R w KQ - 0 1',['e1c1']),
        ('4r1k1/8/8/3pP3/8/8/8/4K3 w - d6 0 1',['e5d6']),
        ('4k3/P7/8/8/8/8/8/4K3 w - - 0 1',['a7a8n']),
        ('r3k2r/4Q3/8/8/8/8/8/4K3 w kq - 0 1',['e7e8']),
        ('7k/8/8/8/8/8/8/K7 w - - 99 45',['a1b1']),
        ('7k/8/8/8/8/8/8/K7 w - - 0 1',
         ['a1b1','h8g8','b1a1','g8h8','a1b1','h8g8','b1a1','g8h8'])]
    comparisons=0; rows=[]
    for index,(initial,actions) in enumerate(fixtures):
        for side in (False,True):
            for live in (False,True):
                private=record(actions,side,initial);private['liveEndpoint']=live
                q=Query.from_public_fixture(private,initial)
                original=BridgePotential(q,library);direct=CountPotential(q,library);python=PythonBridge(private)
                b=FowBoard(initial);keys=(position_key(b),)
                for depth in range(len(actions)+1):
                    # Both current and successor repetition counts must affect p.
                    variants=[keys,keys+(position_key(b),)*2]
                    legal,choices=python.choices(b,Counter(keys),depth) if depth<len(actions) else ([],[])
                    for _,child,_ in choices[:3]:variants.append(keys+(position_key(child),)*2)
                    for ks in variants:
                        f=b.fen(en_passant='fen',promoted=True)
                        a=original.value(f,ks,depth);c=direct.value(f,ks,depth)
                        p=python.value(b,Counter(ks),depth)
                        assert abs(a-c)<1e-12 and abs(c-p)<1e-12,(index,side,live,depth,a,c,p)
                        comparisons+=1
                    if depth<len(actions):b.push(chess.Move.from_uci(actions[depth]));keys+=(position_key(b),)
                # End-to-end fixed work, deadline resumption, default-off parity.
                for mode in ('off','proposal','twisted'):
                    for resample in (False,True):
                        kwargs=dict(library=library,mode=mode,resample=resample)
                        old=BridgeHistorySampler(q,8,seed+index,**kwargs)
                        new=CountHistorySampler(q,8,seed+index,**kwargs)
                        before=semantic(new.export());new.advance(0.);assert before==semantic(new.export())
                        while old.state=='running':
                            old.advance(60.,17);new.advance(60.,17)
                            assert semantic(old.export())==semantic(new.export()),(index,side,mode)
                        one=complete(CountHistorySampler(q,8,seed+index,**kwargs))
                        assert semantic(one)==semantic(new.export())
                        checked=audit(private,one,initial)
                        rows.append(dict(fixture=index,side=side,live=live,mode=mode,resample=resample,**checked))
    return dict(passed=True,potentialComparisons=comparisons,rows=rows,
        threeIndependentScorers=True,defaultOffParity=True,resumption=True,playingGames=0)

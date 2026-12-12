"""Exhaustive small-game support/probability reference for exact lookahead."""
from collections import Counter, defaultdict
import math
import chess
from research.history_particles import (Query,HistorySampler,FowBoard,fow_moves,
    observation,outcome,position_key)
from research.history_particles_lookahead import LookaheadHistorySampler
from benchmarks.history_particles.contracts import record,complete
from benchmarks.history_particles.review import audit


def semantic(value):
    return {k:v for k,v in value.items() if k not in ('elapsed','lookahead')}


def enumerate_reference(query, lookahead):
    own=dict(query.own_moves);last=len(query.observations)-1
    def visit(board,path,counts,target,proposal):
        if len(path)==last:
            return {tuple(path):(target,proposal)}
        if outcome(board,counts) is not None:
            return {}
        legal=fow_moves(board);is_own=board.turn==query.side;ply=len(path)+1
        choices=[]
        for move in legal:
            if is_own and move.uci()!=own[ply]:continue
            child=board.copy(stack=False);child.push(move)
            if observation(child,query.side)!=query.observations[ply]:continue
            next_counts=counts.copy();next_counts[position_key(child)]+=1
            if ply==last and query.live_endpoint and outcome(child,next_counts) is not None:continue
            if lookahead and not is_own and ply<last:
                if outcome(child,next_counts) is not None:continue
                recorded=chess.Move.from_uci(own[ply+1])
                if recorded not in fow_moves(child):continue
                future=child.copy(stack=False);future.push(recorded)
                if observation(future,query.side)!=query.observations[ply+1]:continue
                future_counts=next_counts.copy();future_counts[position_key(future)]+=1
                if (ply+1<last or query.live_endpoint) and outcome(future,future_counts) is not None:continue
            choices.append((move,child,next_counts))
        result={}
        for move,child,next_counts in choices:
            result.update(visit(child,path+[move.uci()],next_counts,
                target if is_own else target/len(legal),
                proposal if is_own else proposal/len(choices)))
        return result
    board=FowBoard(query.initial_fen)
    return visit(board,[],Counter([position_key(board)]),1.,1.)


def run(seed):
    # Black's recorded Nc6 reveals White's d4 pawn. Only d2-d4 can explain
    # the complete two-ply transcript, although many moves fit the first view.
    private=record(['d2d4','b8c6'],side=False);q=Query.from_private(private)
    full=enumerate_reference(q,False);guided=enumerate_reference(q,True)
    assert set(full)==set(guided)=={('d2d4','b8c6')}
    assert full[('d2d4','b8c6')][0]==guided[('d2d4','b8c6')][0]==.05
    assert guided[('d2d4','b8c6')][1]==1.
    before,after=0,0
    for i in range(16):
        control=complete(HistorySampler(q,1,seed+i))
        candidate=complete(LookaheadHistorySampler(q,1,seed+i))
        before+=control['state']=='complete';after+=candidate['state']=='complete'
        audit(private,candidate)
        assert candidate['lookahead']['rejected']>0
    assert after==16

    # Small fully enumerated path space, with two hidden moves and nonuniform
    # legal-action counts. This checks p/q over whole histories, not just boards.
    initial='7k/8/8/8/8/8/N7/K7 w - - 0 1'
    private=record(['a2c3','h8h7','c3b5','h7h8'],side=False,initial=initial)
    q=Query.from_public_fixture(private,initial)
    full=enumerate_reference(q,False);guided=enumerate_reference(q,True)
    assert full and set(full)==set(guided)
    assert all(abs(full[h][0]-guided[h][0])<1e-14 for h in full)
    value=complete(LookaheadHistorySampler(q,1024,seed+20,resample=False))
    audit(private,value,initial)
    mass=defaultdict(float)
    for h in value['histories']:
        path=tuple(h['actions']);p,proposal=guided[path]
        assert abs(h['logTarget']-math.log(p))<1e-12
        assert abs(h['logProposal']-math.log(proposal))<1e-12
        mass[path]+=h['weight']
    total=sum(p for p,_ in full.values())
    tv=.5*sum(abs(mass[h]-p/total) for h,(p,_) in full.items())
    assert tv<.20

    # With no already-recorded own move available, behavior equals the original
    # exactly. No data outside this immutable query can guide sampling.
    short=record(['d2d4'],side=False);q=Query.from_private(short)
    assert semantic(complete(HistorySampler(q,32,seed+21)))==semantic(
        complete(LookaheadHistorySampler(q,32,seed+21)))
    full_record=record(['a2a3','b8c6','a3a4','c6b8'])
    q=Query.from_private(full_record)
    uninterrupted=complete(LookaheadHistorySampler(q,32,seed+22))
    resumed=complete(LookaheadHistorySampler(q,32,seed+22),quantum=7)
    assert semantic(uninterrupted)==semantic(resumed)
    audit(full_record,resumed)
    return dict(passed=True,exactValidHistories=len(full),weightedTotalVariation=tv,
        revealFixture=dict(controlComplete=before,lookaheadComplete=after,attempts=16),
        unchangedTarget=True,noLookaheadBeyondQuery=True,resumptionPassed=True)

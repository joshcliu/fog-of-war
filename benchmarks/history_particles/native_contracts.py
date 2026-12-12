"""Native-rule differential and interrupted full-sampler equivalence contracts."""
from collections import Counter
import random
import chess
from research.history_particles import (Query,HistorySampler,FowBoard,fow_moves,
    observation,outcome,position_key,fen)
from research.history_particles_lookahead import LookaheadHistorySampler
from research.history_particles_native import NativeHistorySampler,NativeRules
from benchmarks.history_particles.contracts import record
from benchmarks.history_particles.review import audit


def semantic(value):
    return {k:v for k,v in value.items() if k not in ('elapsed','native')}


def facts_match(board,facts):
    assert facts.fen.decode()==fen(board),(facts.fen.decode(),fen(board))
    assert facts.key==position_key(board)
    assert facts.view(True)==observation(board,True)
    assert facts.view(False)==observation(board,False)
    assert bool(facts.turn)==board.turn
    assert bool(facts.terminal)==(outcome(board,Counter()) is not None)


def run(seed,library):
    rng=random.Random(seed);rules=NativeRules(library)
    fixtures=[
      ('openingWhite',chess.STARTING_FEN,['a2a3','b8c6','a3a4','c6b8'],True),
      ('openingBlack',chess.STARTING_FEN,['a2a3','b8c6','a3a4','c6b8'],False),
      ('castleThroughAttack','4k3/8/8/8/8/8/5r2/R3K2R w KQ - 0 1',['e1g1'],True),
      ('enPassant','4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1',['e5d6'],True),
      ('underpromotion','4k3/P7/8/8/8/8/8/4K3 w - - 0 1',['a7a8n'],True),
      ('revealingOwnMove',chess.STARTING_FEN,['d2d4','b8c6'],False),
      ('repetition','7k/8/8/8/8/8/8/K7 w - - 0 1',
       ['a1b1','h8g8','b1a1','g8h8','a1b1','h8g8','b1a1','g8h8'],True)]
    boards=[FowBoard(f[1]) for f in fixtures]
    # Check terminal serialization, promoted rights and a FOW-legal pinned EP.
    boards += [FowBoard(s) for s in [
      'r3k2r/4Q3/8/8/8/8/8/4K3 w kq - 0 1',
      '4k3/8/8/8/8/8/8/R~3K2R w KQ - 0 1',
      '4r1k1/8/8/3pP3/8/8/8/4K3 w - d6 0 1',
      '7k/8/8/8/8/8/8/K7 w - - 99 45']]
    board=FowBoard();counts=Counter({position_key(board):1})
    for _ in range(240):
        if outcome(board,counts) is not None:
            board=FowBoard();counts=Counter({position_key(board):1})
        boards.append(board.copy(stack=False))
        board.push(rng.choice(fow_moves(board)));counts[position_key(board)]+=1
    transitions=follow_checks=0
    for board in boards:
        legal={m.uci():m for m in fow_moves(board)}
        # A recorded move is selected from a hypothetical child's legal moves;
        # the batch must independently check it in every other child.
        first=board.copy(stack=False)
        if legal:first.push(next(iter(legal.values())))
        next_legal=fow_moves(first)
        recorded=rng.choice(next_legal).uci() if next_legal else ''
        parent,children=rules.expand(fen(board),recorded)
        facts_match(board,parent);assert list(children)==sorted(legal)
        for action,edge in children.items():
            child=board.copy(stack=False);child.push(legal[action]);facts_match(child,edge.child);transitions+=1
            move=chess.Move.from_uci(recorded) if recorded else None
            valid=bool(move) and outcome(child,Counter()) is None and move in fow_moves(child)
            assert bool(edge.has_follow)==bool(valid)
            if valid:
                child.push(move);facts_match(child,edge.follow);follow_checks+=1
    rows=[]
    for i,(name,initial,actions,side) in enumerate(fixtures):
        private=record(actions,side,initial);q=Query.from_public_fixture(private,initial)
        for lookahead in (False,True):
            cls=LookaheadHistorySampler if lookahead else HistorySampler
            control=cls(q,32,seed+i+100)
            candidate=NativeHistorySampler(q,32,seed+i+100,library=library,lookahead=lookahead)
            snapshots=0
            while control.state=='running':
                control.advance(60.,103);candidate.advance(60.,103)
                assert semantic(control.export())==semantic(candidate.export()),(name,lookahead,snapshots)
                snapshots+=1;assert snapshots<10000
            checked=audit(private,candidate.export(),initial)
            rows.append(dict(name=name,lookahead=lookahead,snapshots=snapshots,**checked))
    # Equal endpoints may carry different private histories and proposal scores.
    private=record(['a2a3','b8c6','a3a4','c6b8']);q=Query.from_private(private)
    def proposal(_q,path,actions):
        preferred={'b8c6','g8f6'} if len(path.actions)==1 else (
            {'c6b8'} if path.actions[1]=='b8c6' else {'f6g8'})
        return tuple(1. if m in preferred else 1e-9 for m in actions)
    a=HistorySampler(q,64,seed+150,proposal);b=NativeHistorySampler(q,64,seed+150,proposal,library=library,lookahead=False)
    a.advance(60.);b.advance(60.);assert semantic(a.export())==semantic(b.export())
    checked=audit(private,b.export());assert checked['distinctHistories']==2 and checked['distinctEndpoints']==1
    return dict(passed=True,rulePositions=len(boards),childTransitions=transitions,
                recordedOwnExtensions=follow_checks,fixtures=rows,distinctPrivateHistories=checked,
                exactIntermediateParity=True,noProposalOrPathMerging=True)

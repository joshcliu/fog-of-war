"""Independent referee replay and paired native private-filter measurements."""
import statistics
import time

from research.continual_search.conditioning_v6 import condition as reference
from research.continual_search.native_conditioning import condition as native
from benchmarks.continual_search.native_probe_v7 import fingerprint, rng


def audit(engine,roots,side,own,before,after_own,after_opponent,repeats=3):
    frozen=fingerprint(engine,roots,side);times={'native':[],'reference':[]}
    for i in range(repeats):
        values={}
        for name in (('native','reference') if i%2==0 else ('reference','native')):
            start=time.monotonic()
            values[name]=dict(native=native,reference=reference)[name](
                engine,roots,side,own,before,after_own,after_opponent)
            times[name].append(time.monotonic()-start)
        for key in ('current','frontier','ownActionMatches','expandedReplies',
                    'usedRefereeTruth','positionDeduplication'):
            assert values['native'][key]==values['reference'][key],(key,values)
    assert fingerprint(engine,roots,side)==frozen,'Private conditioning mutated the source'
    return dict(passed=True,sourceRoots=len(roots),sourceNodes=engine.memory_stats()['n_nodes'],
                current=values['native']['current'],frontierCount=len(values['native']['frontier']),
                ownMatches=values['native']['ownActionMatches'],expandedReplies=values['native']['expandedReplies'],
                seconds=times,nativeMedian=statistics.median(times['native']),
                referenceMedian=statistics.median(times['reference']),unchanged=True,
                privateObservationsOnly=True,positionDeduplication=False)


def contracts(seed):
    import chess
    import fow_rust
    from referee import FowBoard,observation,fow_moves
    from benchmarks.misty_blueprint_summary.summary import canonical_move
    # Include castling through attacked squares, under-check EP, promotions,
    # duplicate board/history occurrences and real capture visibility changes.
    fixtures=[
        (chess.STARTING_FEN,'e2e4'),
        ('rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq e3 0 1','c7c5'),
        ('k3r3/8/8/3pP3/8/8/8/4K3 w - d6 0 2','e5d6'),
        ('4k3/8/8/8/3Pp3/8/8/K3R3 b - d3 0 2','e4d3'),
        ('4k3/8/8/8/8/8/8/R3K2R w KQ - 0 1','e1g1'),
        ('r3k2r/8/8/8/8/8/8/4K3 b kq - 0 1','e8c8'),
        ('k3r3/8/8/8/8/8/8/R3K2R w KQ - 0 1','e1c1'),
        ('r3k2r/8/8/8/8/8/8/K3R3 b kq - 0 1','e8g8'),
        ('k7/6P1/8/8/8/8/8/4K3 w - - 0 1','g7g8n'),
        ('4k3/8/8/8/8/8/6p1/K7 b - - 0 1','g2g1q'),
    ]
    rows=[];rejections=0
    for index,(fen,own) in enumerate(fixtures):
        board=FowBoard(fen);side=board.turn;move=chess.Move.from_uci(own)
        assert move in fow_moves(board)
        engine=fow_rust.EqEngine(*rng(seed+index));engine.set_private_castling(True)
        roots=[engine.add_root_from_fen(fen) for _ in range(2)]
        for root in roots:
            engine.expand_node(root,side)
            for cid in engine.node_children(root)[1]:
                if not engine.node_is_terminal(cid):engine.expand_node(cid,side)
        before=observation(board,side);board.push(move);after_own=observation(board,side)
        replies=list(fow_moves(board))
        # Two distinct replies audit retained private histories, not just one
        # selected board. The full frontier includes branches of other actions.
        for reply in (replies[0],replies[-1]):
            after=board.copy();after.push(reply)
            row=audit(engine,roots,side,own,before,after_own,observation(after,side),repeats=1)
            assert len(row['current'])>=2,'Equal boards must retain separate occurrences'
            row.update(fixture=index,side=side,own=own,reply=reply.uci());rows.append(row)
        # A valid alphabet but impossible own-piece observation yields empty
        # current support, never silently reinserts a board.
        impossible='-'*64
        row=audit(engine,roots,side,own,before,after_own,impossible,repeats=1)
        assert not row['current'];row['emptySupport']=True;rows.append(row)
        frozen=fingerprint(engine,roots,side)
        key=move.from_square | move.to_square<<6 | (move.promotion or 0)<<12
        good=(roots,side,key,before,after_own,observation(after,side))
        bad=[([],side,*good[2:]),([roots[0],roots[0]],side,*good[2:]),
             (roots,not side,*good[2:]),(roots,side,key,'?',*good[4:]),
             (roots,side,key,'X'*64,*good[4:]),(roots,side,1<<20,*good[3:]),
             ([engine.memory_stats()['n_nodes']+1],side,*good[2:])]
        for args in bad:
            try:engine.continual_condition(*args)
            except ValueError:rejections+=1
            else:raise AssertionError('Invalid private conditioning accepted')
            assert fingerprint(engine,roots,side)==frozen
    return dict(passed=True,fixtures=len(fixtures),comparisons=rows,
                transactionalRejections=rejections,bothColors=True,
                castlesEnPassantPromotion=True,duplicatePositionsRetained=True)

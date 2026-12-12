"""Partition controls distinguish private knowledge from hidden-world leakage."""
import random


def run(seed_start):
    import chess
    import fow_rust
    from referee import FowBoard, observation
    from benchmarks.misty_counterfactual_repair.partition import canonical
    cases=[]
    def engine(enabled):
        seed=seed_start+len(cases);state=random.Random(seed).getstate()[1]
        e=fow_rust.EqEngine(list(state[:624]),state[624])
        e.set_private_castling(enabled)
        return e,seed
    def fens(side,blocked=False):
        if blocked:
            a=chess.Board();a.turn=True
        else:a=chess.Board('r3k2r/8/3n4/8/8/8/8/R3K2R w KQkq - 0 1')
        if not side:a=a.mirror()
        b=a.copy();b.castling_rights &= ~chess.BB_RANK_1 if side else ~chess.BB_RANK_8
        return a.fen(),b.fen()
    def add(e,a,b):
        aa=FowBoard(a);bb=FowBoard(b)
        assert aa.turn==bb.turn and observation(aa,aa.turn)==observation(bb,bb.turn)
        roots=[e.add_root_from_fen(f) for f in (a,b)]
        return roots,[e.node_infoset(n) for n in roots]
    def step(e,n,uci):
        fen=e.node_fen(n);b=chess.Board(fen);e.expand_node(n,b.turn)
        keys,children=e.node_children(n)
        matches=[c for k,c in zip(keys,children) if canonical(b,k)==uci]
        assert len(matches)==1,(fen,uci)
        return matches[0]
    for side in (True,False):
        for enabled in (False,True):
            e,seed=engine(enabled);roots,ids=add(e,*fens(side))
            assert (ids[0]!=ids[1])==enabled
            cases.append(dict(seed=seed,kind='available-own-rights',side=side,enabled=enabled,ids=ids))
        e,seed=engine(True);roots,ids=add(e,*fens(side,True));assert ids[0]!=ids[1]
        cases.append(dict(seed=seed,kind='blocked-own-rights',side=side,ids=ids))
        e,seed=engine(True);a=chess.Board(fens(side)[0]);b=a.copy()
        b.castling_rights &= ~chess.BB_RANK_8 if side else ~chess.BB_RANK_1
        roots,ids=add(e,a.fen(),b.fen());assert ids[0]==ids[1]
        cases.append(dict(seed=seed,kind='hidden-opponent-rights-remain-merged',side=side,ids=ids))
        e,seed=engine(True);a=chess.Board(fens(side)[0]);b=a.copy()
        before=chess.D6 if side else chess.D3;after=chess.E6 if side else chess.E3
        piece=b.remove_piece_at(before);assert piece and piece.color!=side;b.set_piece_at(after,piece)
        roots,ids=add(e,a.fen(),b.fen());assert ids[0]==ids[1]
        cases.append(dict(seed=seed,kind='hidden-opponent-piece-remains-merged',side=side,ids=ids))
        e,seed=engine(True);roots,ids=add(e,*fens(side))
        paths=('e1d1','e8d8') if side else ('e8d8','e1d1')
        endpoints=[]
        for n in roots:
            for uci in paths:n=step(e,n,uci)
            endpoints.append(n)
        boards=[FowBoard(e.node_fen(n)) for n in endpoints]
        assert boards[0].fen()==boards[1].fen()
        assert observation(boards[0],side)==observation(boards[1],side)
        endids=[e.node_infoset(n) for n in endpoints];assert endids[0]!=endids[1]
        cases.append(dict(seed=seed,kind='known-history-remembered-after-rights-loss',side=side,ids=endids))
        e,seed=engine(True);roots,ids=add(e,*fens(side))
        try:e.set_private_castling(False)
        except ValueError:pass
        else:raise AssertionError('Changed partition of live tree')
        assert [e.node_infoset(n) for n in roots]==ids
        cases.append(dict(seed=seed,kind='live-partition-change-rejected',side=side,ids=ids))
    assert len(cases)==14
    return dict(passed=True,cases=cases,hiddenTruthNotUsed=True,newGames=0)

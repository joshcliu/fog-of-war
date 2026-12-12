"""Qualify the sampler's inclusion law, root budget and deadline fallback."""
from collections import Counter
import random
from types import SimpleNamespace
import time


def checks(sampler):
    import chess
    for size,count in [(8,3),(129,128),(253,128),(1024,128)]:
        keys = [(i%5,i%11) for i in range(size)]
        total=Counter()
        for offset in range(size):
            idx=sampler.representatives(keys,count,offset)
            assert len(set(idx))==count
            total.update(idx)
        assert len(total)==size and set(total.values())=={count}

    # White on g7 can step onto h7 in the path of the hidden c7 rook.
    fen="7k/2r3K1/8/8/8/8/8/8 w - - 0 1"
    mask,_=sampler.features(fen,chess.WHITE)
    board=chess.Board(fen)
    for sq in chess.scan_forward(chess.BB_KING_ATTACKS[chess.G7] | chess.BB_G7):
        after=board.copy()
        if sq!=chess.G7:
            after.remove_piece_at(chess.G7)
            after.set_piece_at(sq,chess.Piece(chess.KING,chess.WHITE))
        assert bool(mask & chess.BB_SQUARES[sq]) == after.is_attacked_by(chess.BLACK,sq)
    assert mask & chess.BB_H7

    class Pool:
        size=1024
        snapshot=object()
        def validate(self,snapshot):
            assert snapshot is self.snapshot
        def get_by_index(self,idx):
            return [fen.rsplit(" ",1)[0]+" "+str(i+1) for i in idx]
        def sample_root_fens(self,*,n,rng):
            return self.get_by_index(rng.sample(range(self.size), min(n,self.size)))
    pool=Pool()
    pool.native=pool
    for left in (0.0,4.0):
        baseline=random.Random(72091)
        other=random.Random(72091)
        ordinary=pool.sample_root_fens(n=128,rng=baseline)
        turn=SimpleNamespace(search_deadline=time.monotonic()+left)
        selected=sampler.sample(pool,128,other,chess.WHITE,turn)
        assert other.getstate()==baseline.getstate() and len(set(selected))==128
        if left:
            assert turn.root_strata["mode"]=="stratified"
        else:
            assert turn.root_strata["mode"]=="reserve" and selected==ordinary
    pool.size=17
    turn=SimpleNamespace(search_deadline=time.monotonic()+4)
    assert len(sampler.sample(pool,128,other,chess.WHITE,turn))==17 and turn.root_strata["mode"]=="all"
    return dict(exactInclusionChecks=4, kingMobilityFixture=True, engineRngParity=True,
                reserveParity=True, smallBeliefParity=True)


if __name__=="__main__":
    import json
    from pathlib import Path
    import sys
    sys.path.insert(0,str(Path(sys.argv[1]).resolve()))
    from fow_chess import root_strata
    print(json.dumps(checks(root_strata)))

"""Private king-ray geometry, rule scope and interruption regressions."""
import argparse
import json
from pathlib import Path
import random
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]


def main():
    p=argparse.ArgumentParser();p.add_argument('--seed',type=int,required=True);a=p.parse_args()
    import chess
    from referee import FowBoard,observation,fow_moves
    from benchmarks.misty_bridge.adapter import PrivateHistory
    from benchmarks.misty_resilience.emergency import choose as base_choose
    from benchmarks.misty_king_shield.policy import choose,fog_rays,quiet_nonking
    rng=random.Random(a.seed);checks=[]
    def history(fen,side):
        b=FowBoard(fen);h=PrivateHistory(side);h.accept(observation(b,side));return b,h
    # Geometric test independent of the historical game: friendly e8 knight
    # blocks g8 king's west ray before it reaches unknown d8.
    b=chess.Board(None);b.set_piece_at(chess.G8,chess.Piece(chess.KING,False));b.set_piece_at(chess.E8,chess.Piece(chess.KNIGHT,False));b.turn=False
    known={chess.G8,chess.E8,chess.F8,chess.D6};before=fog_rays(b,known,False)
    assert (-1,0) not in before
    after=b.copy();after.push_uci('e8d6');assert fog_rays(after,known,False)[(-1,0)]==chess.D8
    # A second blocker means no new ray; fully known empty rays are not fog.
    b.set_piece_at(chess.F8,chess.Piece(chess.ROOK,False));after=b.copy();after.push_uci('e8d6');assert (-1,0) not in fog_rays(after,known,False)
    assert not fog_rays(after,set(range(64)),False)
    checks.append('blocked, newly opened, second blocker and no-fog rays')
    # Scope: material gains and king moves must not be reclassified as quiet.
    b=FowBoard('7k/P7/8/3pP3/8/8/8/R3K2R w KQ d6 0 1')
    for uci in ('a7a8q','e5d6','e1g1','e1d1'):assert not quiet_nonking(b,chess.Move.from_uci(uci))
    checks.append('promotion, EP, castle and king move scope')
    # A directly visible enemy king remains highest priority.
    b,h=history('8/8/8/8/8/8/k7/R6K w - - 0 1',True);legal=h.legal_moves()
    m,r=choose(h,legal,enabled=True,end=time.monotonic()+.02);assert m.uci()=='a1a2' and r['shieldGuard']['reason']=='royal priority'
    checks.append('royal capture priority')
    transitions=0
    for game in range(8):
        board=FowBoard();histories={s:PrivateHistory(s) for s in (True,False)}
        for ply in range(16):
            for s,h in histories.items():h.accept(observation(board,s))
            h=histories[board.turn];legal=h.legal_moves();assert set(legal)==set(fow_moves(board))
            base,br=base_choose(h,legal,end=time.monotonic()+.02);off,offr=choose(h,legal,end=time.monotonic()+.02)
            assert base==off and br['scores']==offr['scores']
            selected,on=choose(h,legal,enabled=True,end=time.monotonic()+.02)
            assert selected in legal and on['shieldGuard']['completed']
            if on['shieldGuard']['applied']:
                scores={r['move']:r for r in on['scores']};assert tuple(scores[selected.uci()]['rank'][:2])>=tuple(scores[base.uci()]['rank'][:2])
                assert quiet_nonking(board,base) and quiet_nonking(board,selected)
            expired,er=choose(h,legal,enabled=True,end=0.,now=lambda:1.);old,_=base_choose(h,legal,end=0.,now=lambda:1.)
            assert expired==old and not er['shieldGuard']['applied']
            # Inject expiry immediately after the base's last per-move clock
            # check; an incomplete feature pass must retain the base action.
            calls=iter([0.]*(len(legal)+1)+[2.]*1000)
            interrupted,ir=choose(h,legal,enabled=True,end=1.,now=lambda:next(calls))
            assert interrupted==base
            transitions+=1
            safe=[m for m in legal if board.piece_type_at(m.to_square)!=chess.KING]
            if not safe:break
            board.push(rng.choice(safe))
    assert transitions>=100
    print(json.dumps(dict(passed=True,checks=checks,randomPrivateDecisions=transitions,defaultOffParity=True,deadlineRetention=True,scopeAndLegalPassed=True,strengthEvidence=False)),flush=True)


if __name__=='__main__':main()

"""Official-transition facts, special captures and emergency-policy regressions."""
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
    from benchmarks.misty_resilience.emergency import choose as original
    from benchmarks.misty_capture_facts.policy import infer,choose
    rng=random.Random(a.seed);count=inferences=extras=0;checks=[]
    def audit(before,after,side,move,own=None):
        nonlocal count,inferences,extras
        fact=infer(observation(before,side),observation(after,side),side,own);count+=1
        if fact:
            inferences+=1
            assert fact['source']==move.from_square and fact['landing']==move.to_square
            for sq in fact['extraSquares']:
                piece=after.piece_at(sq);assert fact['knowledge'][sq]==(piece.symbol() if piece else '-')
                extras+=1
        return fact
    # Bishop visibility identifies the departing knight; the landing f3 is
    # hidden and attacks the white king h2. No full board enters the policy.
    fen='7k/8/8/8/3n4/4BR2/7K/8 b - - 0 1'
    b=FowBoard(fen);after=b.copy();m=chess.Move.from_uci('d4f3');assert m in fow_moves(b);after.push(m)
    fact=audit(b,after,True,m);assert fact and fact['piece']=='n'
    h=PrivateHistory(True);h.accept(observation(b,True));h.accept(observation(after,True));h.ply=2
    legal=h.legal_moves();base,br=original(h,legal,end=time.monotonic()+.02)
    selected,row=choose(h,legal,enabled=True,end=time.monotonic()+.02)
    def loses(move):
        board=after.copy();board.push(move);king=board.king(True)
        return king is None or any(x.to_square==king for x in fow_moves(board))
    assert loses(base) and not loses(selected),(base,selected)
    assert not row['hiddenSafetyCertified'] and row['captureFact']
    before_view=h.current;off,offrow=choose(h,legal,enabled=False,end=time.monotonic()+.02)
    assert off==base and offrow['scores']==br['scores'] and h.current==before_view
    expired,ex=choose(h,legal,enabled=True,end=0.,now=lambda:1.)
    old,_=original(h,legal,end=0.,now=lambda:1.);assert expired==old and ex['captureFact'] is None
    checks.append(dict(case='hidden knight',base=base.uci(),candidate=selected.uci(),extraFacts=len(fact['extraSquares']),baseImmediateLoss=True,candidateImmediateLoss=False))
    mirror=b.mirror();mirror_after=after.mirror();mirror_move=chess.Move(chess.square_mirror(m.from_square),chess.square_mirror(m.to_square))
    assert audit(mirror,mirror_after,False,mirror_move)
    # En passant must locate the capturing pawn on its landing, not on the
    # disappeared victim square. Synthetic partial masks are intentionally
    # weaker than a full sensor view and still must yield only true facts.
    ep=FowBoard('7k/8/8/8/2Pp4/8/8/7K b - c3 0 1');epafter=ep.copy();epmove=chess.Move.from_uci('d4c3');epafter.push(epmove)
    def partial(board,hide):
        return ''.join('?' if s in hide else (board.piece_at(s).symbol() if board.piece_at(s) else '-') for s in range(64))
    f=infer(partial(ep,set()),partial(epafter,{chess.C3}),True,chess.Move.from_uci('c2c4'))
    assert f and f['enPassant'] and f['landing']==chess.C3 and f['knowledge'][chess.C4]=='-'
    assert infer(partial(ep,set()),partial(epafter,{chess.C3}),True,None) is None
    promotion=FowBoard('7k/8/8/8/8/8/p7/1R5K b - - 0 1');pa=promotion.copy();pa.push_uci('a2b1q')
    assert infer(partial(promotion,set()),partial(pa,{chess.B1}),True,None) is None
    checks.append(dict(case='en-passant and ambiguous promotion',passed=True))
    # Sweep every legal opponent move in sparse boards plus fresh legal random
    # histories. Truth is used only after inference to check asserted facts.
    starts=[fen,'7k/1R6/8/8/8/8/2B5/1r2K3 b - - 0 1',chess.STARTING_FEN]
    for i in range(20):
        board=FowBoard(starts[i%len(starts)])
        last_own={True:None,False:None}
        for _ in range(12):
            side=not board.turn;moves=[m for m in fow_moves(board) if board.piece_type_at(m.to_square)!=chess.KING]
            if not moves:break
            for move in moves:
                end=board.copy();end.push(move);audit(board,end,side,move,last_own[side])
            chosen=rng.choice(moves);last_own[board.turn]=chosen;board.push(chosen)
    assert count>100 and inferences>=2
    print(json.dumps(dict(passed=True,checks=checks,officialTransitions=count,officialInferences=inferences,extraFactsChecked=extras,defaultOffParity=True,expiredParity=True,originalHistoryUnchanged=True,strengthEvidence=False)),flush=True)


if __name__=='__main__':main()

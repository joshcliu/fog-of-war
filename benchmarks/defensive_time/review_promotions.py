"""Trace what actually happened after the engine declined each proposed pawn push."""
from collections import Counter
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
from referee import FowBoard, fow_moves, observation
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save


def witnesses(fen, move):
    b=FowBoard(fen)
    actor=b.turn
    b.push_uci(move)
    assert b.king(not actor) is not None
    denials=[]
    promotes=0
    wins=0
    if b.is_attacked_by(not actor,b.king(actor)):
        return dict(exposedImmediately=True,safePromotionReplies=0,concededWins=0,denials=[])
    for reply in fow_moves(b):
        b.push(reply)
        if b.is_attacked_by(actor,b.king(not actor)):
            wins+=1
            b.pop()
            continue
        moves=sorted((m for m in fow_moves(b) if m.promotion==chess.QUEEN),
                     key=lambda m:(m.from_square%8 != m.to_square%8,m.uci()))
        reason="no legal queen promotion"
        attackers=[]
        if moves:
            prom=moves[0]
            b.push(prom)
            if b.is_attacked_by(not actor,b.king(actor)):
                reason="king exposed"
                sq=b.king(actor)
            elif b.is_attacked_by(not actor,prom.to_square):
                reason="queen attacked"
                sq=prom.to_square
            else:
                reason=None
            if reason:
                attackers=[chess.square_name(s) for s in b.attackers(not actor,sq)]
            b.pop()
        if reason:
            denials.append(dict(reply=reply.uci(),reason=reason,attackers=attackers))
        else:
            promotes+=1
        b.pop()
    return dict(exposedImmediately=False,safePromotionReplies=promotes,concededWins=wins,denials=denials)


def review(out):
    tally=Counter()
    rows=[]
    for r in read(out/"result.json")["positions"]:
        b=FowBoard(r["fen"])
        white=b.turn
        move=r["moves"][1]
        folder=ROOT/"results"/r["cohort"]/r["game"]/"game"
        replay=read(folder/"replay.json")
        frames=replay["frames"]
        assert frames[r["ply"]]["white" if white else "black"]==observation(b,white)
        result=replay["result"]
        outcome="D" if result=="1/2-1/2" else "W" if (result=="1-0")==white else "L"
        tally[outcome]+=1
        pr=witnesses(r["fen"],move)
        assert r["advance"]==(pr["safePromotionReplies"]>0 and not pr["exposedImmediately"] and not pr["denials"])
        pawn=chess.parse_square(move[:2])
        pawn_promoted=None
        for f in frames[r["ply"]+1:]:
            m=chess.Move.from_uci(f["move"])
            if b.turn==white and m.from_square==pawn:
                if m.promotion:
                    pawn_promoted=dict(move=m.uci(),ply=f["ply"])
                    break
                pawn=m.to_square
            b.push(m)
            if b.piece_at(pawn)!=chess.Piece(chess.PAWN,white):
                break
        tally["pawnEventuallyPromoted"]+=int(pawn_promoted is not None)
        rows.append(dict(game=r["game"],ply=r["ply"],moves=r["moves"],witness=pr,
                         nativeResult=outcome,actualPliesLeft=len(frames)-1-r["ply"],pawnPromotion=pawn_promoted))
    save(out/"replay-review.json",dict(nativeOutcomes=tally,positions=rows))
    print(out.name,dict(tally))


if __name__=="__main__":
    with compute_slot("inspect promotion defenses and the native continuations"):
        for arg in sys.argv[1:]:
            review(Path(arg))

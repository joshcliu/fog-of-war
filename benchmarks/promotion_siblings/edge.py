"""One-step private belief update that attaches the prior to an actual opponent move."""
from collections import Counter,defaultdict
from functools import lru_cache
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
from referee import FowBoard, fow_moves, observation, position_key
from benchmarks.promotion_siblings.policy import TYPES

COUNTS={"q":721,"r":43,"b":13,"n":20}


@lru_cache(maxsize=4096)
def transitions(fen,white,own,first,second):
    b=FowBoard(fen)
    if b.turn!=white or chess.Move.from_uci(own) not in fow_moves(b):
        return ()
    b.push_uci(own)
    if b.is_attacked_by(b.turn,b.king(white)) or observation(b,white)!=first:
        return ()
    moves=fow_moves(b)
    events=[]
    for m in moves:
        b.push(m)
        terminal=b.is_attacked_by(white,b.king(not white))
        if not terminal and observation(b,white)==second:
            kind=chess.piece_symbol(m.promotion) if m.promotion else None
            target=m.to_square if kind and second[m.to_square]=="?" else None
            prior=(.5+2*COUNTS[kind]/797) if kind else 1.
            events.append((b.fen(en_passant="fen"),target,1/len(moves),prior/len(moves)))
        b.pop()
    return tuple(events)


def distribution(fens,white,own,first,second):
    # Check for an enemy pawn on its penultimate rank before the expensive enumeration.
    # An own move cannot create a new enemy pawn; it can only remove one.
    rank=1 if white else 6
    pawn="p" if white else "P"
    if not any(pawn in fen.split("/",8)[7-rank].split()[0] for fen in fens):
        return {},set()
    combined=defaultdict(lambda:[0.,0.])
    active=set()
    for fen in fens:
        for after,target,w0,w1 in transitions(fen,white,own,first,second):
            v=combined[after]
            v[0]+=w0
            v[1]+=w1
            if target is not None:
                active.add(target)
    return dict(combined),active

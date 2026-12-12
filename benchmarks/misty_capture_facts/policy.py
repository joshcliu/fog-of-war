"""One-transition private facts from a uniquely identified enemy capture.

These facts expire before the next move. They are never fed into the main
belief, move generator, wire protocol or a purported full-board posterior.
"""
from types import SimpleNamespace
import time

import chess

from benchmarks.misty_bridge.adapter import decode
from benchmarks.misty_resilience.emergency import choose as base_choose


def infer(before,after,side,last_own_move=None):
    if before is None:return None
    _,old=decode(before);_,new=decode(after)
    if any(p.color==side and old.get(s)!=p for s,p in new.items()):return None
    lost=[s for s,p in old.items() if p.color==side and new.get(s)!=p]
    vacated=[s for s,p in old.items() if p.color!=side and after[s]=='-']
    if len(lost)!=1 or len(vacated)!=1:return None
    target,source=lost[0],vacated[0];victim=old[target];piece=old[source]
    if victim.piece_type==chess.KING:return None
    df=chess.square_file(target)-chess.square_file(source)
    dr=chess.square_rank(target)-chess.square_rank(source)
    kind=piece.piece_type;landing=target;ep=False
    if kind==chess.PAWN:
        direction=1 if piece.color else -1
        if abs(df)==1 and dr==direction:
            # With the landing hidden, promotion type is not uniquely known.
            if chess.square_rank(target) in (0,7):return None
        elif abs(df)==1 and dr==0 and victim.piece_type==chess.PAWN and last_own_move:
            if (last_own_move.to_square!=target or abs(last_own_move.to_square-last_own_move.from_square)!=16
                    or chess.square_rank(target)!=(3 if side else 4)):
                return None
            landing=target+8*direction;ep=True
            if before[landing] not in '?-':return None
        else:return None
    elif kind==chess.KNIGHT:
        if sorted((abs(df),abs(dr)))!=[1,2]:return None
    elif kind==chess.KING:
        if max(abs(df),abs(dr))!=1:return None
    else:
        diagonal=abs(df)==abs(dr) and df!=0
        straight=(df==0) != (dr==0)
        if not ((kind in (chess.BISHOP,chess.QUEEN) and diagonal) or
                (kind in (chess.ROOK,chess.QUEEN) and straight)):return None
        if any(before[s] not in '?-' for s in chess.SquareSet(chess.between(source,target))):return None
    # Only add information when the captured piece's replacement is hidden.
    if after[landing]!='?':return None
    expected=list(before);expected[source]='-';expected[target]='-';expected[landing]=piece.symbol()
    if any(a!='?' and b!='?' and a!=b for a,b in zip(expected,after)):return None
    enriched=''.join(b if b!='?' else a for a,b in zip(expected,after))
    extra=[s for s,(a,b) in enumerate(zip(after,enriched)) if a=='?' and b!='?']
    assert landing in extra
    return dict(source=source,landing=landing,capturedSquare=target,piece=piece.symbol(),
                enPassant=ep,extraSquares=extra,knowledge=enriched,
                provenance='single uniquely identified opponent capture; one decision only')


def choose(history,legal,recent=(),*,last_own_move=None,enabled=False,end,now=time.monotonic):
    fact=None
    if enabled and now()<end and history.ply>0 and (history.ply%2==0)==history.side:
        fact=infer(history.previous,history.current,history.side,last_own_move)
    # A capture cannot have been the opponent's double pawn push. The provided
    # legal list remains the authoritative current-private-action list.
    view=history if fact is None else SimpleNamespace(current=fact['knowledge'],previous=None,
                                                    side=history.side,rights=history.rights)
    move,result=base_choose(view,legal,recent,end=end,now=now)
    result=dict(result,captureFact=fact,enabled=enabled,legalListModified=False)
    return move,result

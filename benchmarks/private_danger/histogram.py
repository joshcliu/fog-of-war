"""King-square telemetry from existing FEN samples; runs after move commitment."""
from collections import Counter
import time


def king_square(fen, king):
    board=fen.partition(" ")[0]
    pos=board.index(king)
    start=board.rfind("/",0,pos)+1
    row=board.count("/",0,pos)
    col=sum(int(ch) if ch.isdigit() else 1 for ch in board[start:pos])
    return 8*(7-row)+col


def append_histogram(row, turn, white):
    roots=getattr(turn,"private_census_roots",None)
    guard=row.get("kingGuard") or {}
    if not roots or not guard.get("completed"):
        return
    assert len(roots)==guard["worlds"] and (guard["digest"],guard["endpoint"])==(row["digest"],row["endpoint"])
    start=time.monotonic()
    king="k" if white else "K"
    a=Counter(king_square(fen,king) for fen in roots[::2])
    b=Counter(king_square(fen,king) for fen in roots[1::2])
    row["privateKingCensus"]=dict(halfA=dict(a),halfB=dict(b),sampleSize=len(roots),seconds=time.monotonic()-start)

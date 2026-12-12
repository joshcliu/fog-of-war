"""Independent three-ply reference using the competition rules for the exact short horizon."""
from collections import Counter
import chess
from referee import FowBoard, fow_moves, outcome, position_key

def reference(fen, action):
    b=FowBoard(fen)
    own=b.turn
    chosen=chess.Move.from_uci(action)
    assert chosen in fow_moves(b)
    b.push(chosen)
    terminal=outcome(b,Counter())
    if terminal:
        return [int(terminal[0]==("0-1" if own else "1-0")),0,0,0]
    replies=fow_moves(b)
    forced=narrow=0
    for m in replies:
        b.push(m)
        end=outcome(b,Counter())
        if end:
            forced+=int(end[0]==("0-1" if own else "1-0"))
        else:
            safe=0
            for d in fow_moves(b):
                b.push(d)
                e=outcome(b,Counter())
                safe+=int(e is None or e[0]!=("0-1" if own else "1-0"))
                b.pop()
                if safe==2:break
            forced+=int(safe==0)
            narrow+=int(safe==1)
        b.pop()
    return [0,len(replies),forced,narrow]


def check(oracle, archive):
    fixed=[("k7/8/2K5/3Q4/8/8/8/8 b - - 0 1","a8a7"),
           ("4k3/P7/8/8/8/8/7p/4K3 w - - 0 1","a7a8n"),
           ("4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 8","e5d6"),
           ("4kr2/8/8/8/8/8/8/R3K2R w KQ - 0 8","e1g1"),
           ("k7/8/2K5/3Q4/8/8/8/8 w - - 99 50","d5d6"),
           ("8/2k5/8/8/2q5/8/4P3/K7 w - - 0 20","e2e4")]
    checks=[]
    for fen,action in fixed+archive:
        expected=reference(fen,action)
        got=oracle.counts(fen,action)
        assert got==expected,(fen,action,got,expected)
        checks.append(dict(fen=fen,action=action,counts=got))
    return checks

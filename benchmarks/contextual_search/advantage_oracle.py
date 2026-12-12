"""Independent Python referee implementation for a small set of complete game trees."""
from collections import Counter, defaultdict
import math
import chess
import numpy as np
from referee import FowBoard, observation, outcome, fow_moves
from benchmarks.contextual_search.reply_views import oracle as reply_oracle
from benchmarks.contextual_search.advantage_policy import forecast

PRICE={chess.PAWN:1,chess.KNIGHT:3,chess.BISHOP:3,chess.ROOK:5,chess.QUEEN:9,chess.KING:0}


def leaf(board,side):
    ended=outcome(board,Counter())
    if ended:
        return .5 if ended[0]=="1/2-1/2" else float((ended[0]=="1-0")==side)
    delta=sum(PRICE[k]*(len(board.pieces(k,side))-len(board.pieces(k,not side))) for k in PRICE)
    gain=0
    for m in fow_moves(board):
        captured=board.piece_type_at(m.to_square)
        prize=PRICE.get(captured,int(board.is_en_passant(m)))
        if prize<=gain:
            continue
        board.push(m)
        risk=PRICE[board.piece_type_at(m.to_square)] if board.is_attacked_by(side,m.to_square) else 0
        board.pop()
        gain=max(gain,prize-risk)
    return 1/(1+math.exp(-(delta-gain)/6))


def verify():
    fixtures=[([chess.STARTING_FEN],"e2e4"),(["4k2r/8/8/8/8/8/P7/1K6 w - - 0 1",
             "r3k3/8/8/8/8/8/P7/1K6 w - - 0 1"],"a2a3")]
    records=[]
    for fens,move in fixtures:
        prior={f:1./len(fens) for f in fens}
        side=FowBoard(fens[0]).turn
        views={observation(FowBoard(f),side) for f in fens}
        assert len(views)==1
        got=forecast(prior,views.pop(),side,move)
        groups=defaultdict(list)
        terminal=second=win=exposure=best=0.
        edges=0
        for fen,w in prior.items():
            b=FowBoard(fen)
            b.push_uci(move)
            exposure+=w*int(b.is_attacked_by(not side,b.king(side)))
            for reply,(first,next_view,end,p) in reply_oracle(fen,move).items():
                edges+=int(bool(reply))
                mass=w*p
                if end:
                    value={1:1.,2:0.,3:.5}[end]
                    win+=mass*(end==1)
                    terminal+=mass*value
                    second+=mass*value**2
                    continue
                b.push_uci(reply.decode())
                menu={}
                for follow in fow_moves(b):
                    b.push(follow)
                    menu[follow.uci()]=leaf(b,side)
                    b.pop()
                b.pop()
                groups[first,next_view].append((mass,menu))
                best+=mass*max(menu.values())
        shared=terminal
        for group in groups.values():
            total=sum(m for m,_ in group)
            legal=set.intersection(*(set(menu) for _,menu in group))
            score=max(sum(m*menu[a] for m,menu in group) for a in legal)
            shared+=score
            second+=score**2/total
        expected=[1.,exposure,win,terminal+best,shared,math.sqrt(max(0.,second-shared**2)),len(groups),edges]
        assert np.allclose(got,expected,atol=2e-8,rtol=1e-9),(got,expected)
        records.append(dict(fens=fens,move=move,expected=expected,measured=got))
    return records

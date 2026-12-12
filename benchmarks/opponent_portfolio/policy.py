"""Private, history-free continuation policies and finite-root action estimates."""
from collections import Counter
import random
import time
import chess
from referee import FowBoard, fow_moves, observation, outcome, position_key
from benchmarks.private_reply_value.probe import capture_choice, material

VALUES={'p':1,'n':3,'b':3,'r':5,'q':9,'k':100}
HOME={True:(chess.E1,chess.G1,chess.C1),False:(chess.E8,chess.G8,chess.C8)}


def pursue(view, seat, menu):
    """Pressure visible enemy king, or its three standard home squares when unseen."""
    visible=chess.Board(None)
    visible.turn=seat
    visible.set_piece_map({s:chess.Piece.from_symbol(c) for s,c in enumerate(view) if c not in '-?'})
    target=visible.king(not seat)
    targets=HOME[not seat] if target is None else (target,)
    def rank(uci):
        m=chess.Move.from_uci(uci)
        piece=visible.piece_at(m.from_square)
        assert piece is not None and piece.color==seat and view[m.to_square]!='?'
        victim=VALUES.get(view[m.to_square].lower(),0)
        if victim==100:
            return 1000.
        sq=m.to_square
        occupied=(visible.occupied & ~chess.BB_SQUARES[m.from_square]) | chess.BB_SQUARES[sq]
        kind=m.promotion or piece.piece_type
        if kind==chess.PAWN:
            attacks=chess.BB_PAWN_ATTACKS[seat][sq]
        elif kind==chess.KNIGHT:
            attacks=chess.BB_KNIGHT_ATTACKS[sq]
        elif kind==chess.KING:
            attacks=chess.BB_KING_ATTACKS[sq]
        else:
            attacks=0
            if kind in (chess.BISHOP,chess.QUEEN):
                attacks |= chess.BB_DIAG_ATTACKS[sq][chess.BB_DIAG_MASKS[sq]&occupied]
            if kind in (chess.ROOK,chess.QUEEN):
                attacks |= chess.BB_RANK_ATTACKS[sq][chess.BB_RANK_MASKS[sq]&occupied]
                attacks |= chess.BB_FILE_ATTACKS[sq][chess.BB_FILE_MASKS[sq]&occupied]
        best=max(2.*bool(chess.BB_SQUARES[t]&attacks)+.14*(chess.BB_KING_ATTACKS[t]&attacks).bit_count()
                 +.17*(chess.square_distance(m.from_square,t)-chess.square_distance(m.to_square,t))
                 for t in targets)
        return best+.32*victim+.4*bool(m.promotion)-.7*(piece.piece_type==chess.KING)
    return max(sorted(menu),key=rank)


def turn(board, side, reps):
    end=outcome(board,reps)
    if end:
        return 0. if end[0]=='1/2-1/2' else (1. if (end[0]=='1-0')==side else -1.)
    return None


def line(fen, first, style):
    board=FowBoard(fen)
    side=board.turn
    before=material(board,side)
    reps=Counter({position_key(board):1})
    legal=fow_moves(board)
    assert chess.Move.from_uci(first) in legal
    board.push_uci(first)
    reps[position_key(board)]+=1
    for depth in range(1,6):
        value=turn(board,side,reps)
        if value is not None:
            return value,depth
        if depth==5:
            return max(-15,min(15,material(board,side)-before))/20.,depth
        seat=board.turn
        view=observation(board,seat)
        menu=[m.uci() for m in fow_moves(board)]
        move=pursue(view,seat,menu) if seat!=side and style=='pressure' else capture_choice(view,menu)
        board.push_uci(move)
        reps[position_key(board)]+=1


def challenger(row, legal):
    guard=row.get('kingGuard') or {}
    v=guard.get('values',{})
    m=row['move']
    counts=guard.get('counts',{})
    n=guard.get('worlds',0)
    if (not guard.get('completed') or not n or m not in v or m not in counts or counts[m][0]!=n
            or guard.get('digest')!=row['digest'] or guard.get('endpoint')!=row['endpoint']):
        return None
    viable=[a for a in legal if a!=m and a in v and len(counts.get(a,()))==2
            and counts[a][0]==n and counts[a][1]<=counts[m][1] and v[a]>=v[m]-.2]
    return min(viable,key=lambda a:(-v[a],a),default=None)


def estimate(view,legal,pair,roots,seed):
    rng=random.Random(seed)
    fens=rng.sample(sorted(set(roots)), 8)
    for fen in fens:
        b=FowBoard(fen)
        assert observation(b,b.turn)==view and sorted(m.uci() for m in fow_moves(b))==sorted(legal)
    # Distinct timed passes. Each policy has the same maximum and can discard
    # an incomplete root pair without using its result. Check once per pair.
    arms={'single':['capture']*8, 'portfolio':['capture','pressure']*4, 'pressure':['pressure']*8}
    order=list(arms)
    rng.shuffle(order)
    results={}
    for name in order:
        start=time.monotonic()
        entries=[]
        for fen,style in zip(fens,arms[name]):
            if time.monotonic()-start>=.15:
                break
            entry=[line(fen,m,style) for m in pair]
            if time.monotonic()-start>=.15:
                break
            entries.append(entry)
        elapsed=time.monotonic()-start
        n=len(entries)
        # Use complete style pairs; one isolated style has no special voting weight.
        n-=n%2
        gap=sum(b[0]-a[0] for a,b in entries[:n])/n if n else 0.
        results[name]=dict(pairedRoots=n,lines=entries[:n],seconds=elapsed,gap=gap,
                           choice=int(n>=4 and gap>=.03))
    return dict(roots=fens,order=order,arms=results)

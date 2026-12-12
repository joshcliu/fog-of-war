"""A private-history estimate of immediate king danger for each available move."""
from functools import lru_cache
import chess

TYPES = "pnbrqk"


@lru_cache(maxsize=128)
def geometry(king, white):
    x,y=chess.square_file(king),chess.square_rank(king)
    rays=[]
    for dx,dy in ((1,0),(-1,0),(0,1),(0,-1),(1,1),(-1,-1),(1,-1),(-1,1)):
        squares=[]
        for distance in range(1,8):
            a,b=x+dx*distance,y+dy*distance
            if not (0<=a<8 and 0<=b<8):
                break
            squares.append(chess.square(a,b))
        rays.append(("bq" if dx and dy else "rq",squares))
    hops=[]
    for piece, mask in (("n",chess.BB_KNIGHT_ATTACKS[king]),("k",chess.BB_KING_ATTACKS[king]),
                        ("p",chess.BB_PAWN_ATTACKS[white][king])):
        hops.append((piece,tuple(chess.scan_forward(mask))))
    return rays,hops


def context(view,memory,ages,king,white):
    def enemy(symbol):
        return symbol.islower() if white else symbol.isupper()
    rays,hops=geometry(king,white)
    features=[]
    for diagonal in (False,True):
        certain=possible=short=long=unknown=0.
        for allowed,path in rays:
            if ("b" in allowed)!=diagonal:
                continue
            clear=1.
            for sq in path:
                current=view[sq]
                if current=="?":
                    unknown+=clear
                    seen=memory[sq]
                    if enemy(seen) and seen.lower() in allowed:
                        short=max(short,clear*2**(-ages[sq]/8))
                        long=max(long,clear*2**(-ages[sq]/32))
                    clear*=.8
                elif current!="-":
                    if enemy(current) and current.lower() in allowed:
                        possible=max(possible,clear)
                        certain=max(certain,float(clear==1.))
                    break
        features.extend((certain,possible,short,long,unknown/16))
    for piece,squares in hops:
        seen_now=short=long=0.
        unseen=0
        for sq in squares:
            if view[sq]=="?":
                unseen+=1
                if enemy(memory[sq]) and memory[sq].lower()==piece:
                    short=max(short,2**(-ages[sq]/8))
                    long=max(long,2**(-ages[sq]/32))
            if enemy(view[sq]) and view[sq].lower()==piece:
                seen_now=1.
        features.extend((seen_now,short,long,unseen/max(1,len(squares))))
    return features


def choices(features):
    view=features["view"]
    white=features["side"]=="white"
    king=view.index("K" if white else "k")
    before=context(view,features["memory"],features["ages"],king,white)
    output=[]
    for uci in features["legal"]:
        move=chess.Move.from_uci(uci)
        src,dst=move.from_square,move.to_square
        symbol=view[src]
        piece=symbol.lower()
        castle=piece=="k" and abs(src-dst)==2
        ep=piece=="p" and dst==features["ep"] and view[dst]=="-" and chess.square_file(src)!=chess.square_file(dst)
        after=list(view)
        after[src]="-"
        after[dst]=symbol
        if castle:
            rook_from=src+3 if dst>src else src-4
            rook_to=src+1 if dst>src else src-1
            after[rook_to]=view[rook_from]
            after[rook_from]="-"
        if ep:
            after[dst-8 if white else dst+8]="-"
        post_king=dst if piece=="k" else king
        new=context(after,features["memory"],features["ages"],post_king,white)
        extra=[float(piece==kind) for kind in TYPES]
        extra.extend((float(castle),float(ep or view[dst].isalpha()),min(features["ply"],120)/120,
                      view.count("?")/64,chess.square_distance(king,src)/7,chess.square_distance(post_king,dst)/7))
        output.append([1.,*extra,*before,*new])
    return output


def select(native, strategy, risks):
    if risks[native]<.25:
        return native
    alternatives=[m for m,p in strategy.items() if p>=.10 and risks[m]<=risks[native]-.15]
    if alternatives:
        return min(alternatives,key=lambda m:(-strategy[m],risks[m],m))
    return native

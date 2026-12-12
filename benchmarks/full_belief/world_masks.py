"""Query tactical exposures against a correlated set of complete hidden layouts."""
import ctypes
import sys

import chess
import numpy as np

P, N, B, R, Q, K = range(1,7)
U64 = ctypes.POINTER(ctypes.c_uint64)
STR = ctypes.POINTER(ctypes.c_char_p)


def rays(square):
    result = []
    for dx,dy in ((1,0),(-1,0),(0,1),(0,-1),(1,1),(1,-1),(-1,1),(-1,-1)):
        x,y = square%8+dx,square//8+dy
        ray = []
        while 0<=x<8 and 0<=y<8:
            ray.append(8*y+x)
            x,y=x+dx,y+dy
        result.append(ray)
    return result


RAYS = [rays(s) for s in chess.SQUARES]
LEAP_SOURCES = {(s,side):[(role,i) for role,mask in (
    (P,chess.BB_PAWN_ATTACKS[not side][s]),(N,chess.BB_KNIGHT_ATTACKS[s]),(K,chess.BB_KING_ATTACKS[s]))
    for i in chess.scan_forward(mask)] for s in chess.SQUARES for side in (False,True)}


def strings(values):
    return (ctypes.c_char_p*len(values))(*(s.encode("ascii") for s in values))


class Library:
    def __init__(self, path):
        self.so = ctypes.CDLL(str(path))
        self.so.index_worlds.argtypes = [STR,ctypes.c_int,U64,ctypes.POINTER(ctypes.c_int8),ctypes.POINTER(ctypes.c_int)]
        self.so.scalar_worlds.argtypes = [STR,ctypes.c_int,STR,ctypes.c_int,ctypes.POINTER(ctypes.c_int32)]

    def scalar(self, fens, moves):
        out = np.zeros((len(moves),64,2),np.int32)
        rc = self.so.scalar_worlds(strings(fens),len(fens),strings(moves),len(moves),
                                   out.ctypes.data_as(ctypes.POINTER(ctypes.c_int32)))
        if rc:raise ValueError("invalid private input to scalar reference")
        return out


class WorldIndex:
    def __init__(self, library, fens):
        if not fens:raise ValueError("empty world set")
        n = len(fens)
        masks = np.zeros((7,64,(n+63)//64),np.uint64)
        own = np.zeros(64,np.int8)
        side = ctypes.c_int()
        rc = library.so.index_worlds(strings(fens),n,masks.ctypes.data_as(U64),
                                    own.ctypes.data_as(ctypes.POINTER(ctypes.c_int8)),ctypes.byref(side))
        if rc:raise ValueError(f"incompatible private world set ({rc})")
        self.sets = [[int.from_bytes(mask.astype("<u8",copy=False).tobytes(), "little") for mask in group] for group in masks]
        self.side = side.value==1
        self.all = (1<<n)-1
        self.own = own.tolist()
        self.king = self.own.index(K)
        self.size_bytes = sum(sys.getsizeof(i) for row in self.sets for i in row)

    def counts(self, moves):
        """Input is the player's previously verified legal menu at this information set."""
        all_worlds = self.all
        out = np.zeros((len(moves),64,2),np.int32)
        for j,name in enumerate(moves):
            move = chess.Move.from_uci(name)
            src,dst = move.from_square,move.to_square
            own = self.own.copy()
            piece = own[src]
            if not piece or own[dst] or self.sets[0][dst] not in (0,all_worlds):
                raise ValueError("move has incompatible support")
            active = all_worlds ^ self.sets[K][dst]
            if not active:continue
            removed = {dst}
            if piece==P and src%8!=dst%8 and not self.sets[0][dst]:
                ep = dst + (-8 if self.side else 8)
                if self.sets[P][ep]!=all_worlds:raise ValueError("incompatible en passant")
                removed.add(ep)
            own[src]=0
            own[dst]=move.promotion or piece
            if piece==K and abs(src-dst)==2:
                rook = src+(3 if dst>src else -4)
                if own[rook]!=R:raise ValueError("missing castling rook")
                own[rook]=0
                own[src+(1 if dst>src else -1)]=R
            empty = [0 if own[s] else (all_worlds if s in removed else all_worlds ^ self.sets[0][s])
                     for s in chess.SQUARES]
            for target,role in enumerate(own):
                if role<P+1:continue
                attacks,defends = 0,0
                for k,s in LEAP_SOURCES[target,not self.side]:
                    if s not in removed:attacks |= self.sets[k][s]
                for k,s in LEAP_SOURCES[target,self.side]:
                    if own[s]==k:
                        defends=all_worlds
                        break
                for i,ray in enumerate(RAYS[target]):
                    slider = R if i<4 else B
                    clear = active
                    for s in ray:
                        if own[s]:
                            if own[s] in (slider,Q):defends |= clear
                            break
                        if s not in removed:
                            attacks |= clear & (self.sets[slider][s] | self.sets[Q][s])
                        clear &= empty[s]
                        if not clear:break
                attacks &= active
                out[j,target] = attacks.bit_count(),(attacks & ~defends).bit_count()
        return out

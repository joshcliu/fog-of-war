"""Classify geometric replies, and sample equally weighted private tactical signatures."""
import ctypes
import random
import numpy as np


class Kernel:
    def __init__(self, path):
        self.library = ctypes.CDLL(str(path))
        strings = ctypes.POINTER(ctypes.c_char_p)
        self.library.tactical_rows.argtypes = [strings,ctypes.c_int,strings,ctypes.c_int,ctypes.POINTER(ctypes.c_ubyte)]
        self.library.tactical_rows.restype = ctypes.c_int

    def evaluate(self, fens, moves):
        c_fens = (ctypes.c_char_p * len(fens))(*(f.encode() for f in fens))
        c_moves = (ctypes.c_char_p * len(moves))(*(m.encode() for m in moves))
        out = np.empty((len(fens), len(moves)), dtype=np.uint8)
        result = self.library.tactical_rows(c_fens,len(fens),c_moves,len(moves),
                                             out.ctypes.data_as(ctypes.POINTER(ctypes.c_ubyte)))
        if result:
            raise ValueError("invalid private FEN or move in tactical kernel")
        return out


def representatives(rows, count, rng):
    if len(rows) <= count:
        return list(range(len(rows)))
    # Prioritize the king mask in the ordering; then group identical recapture masks.
    # Independent random offset gives every board the same inclusion probability.
    danger = np.packbits((rows & 1) != 0, axis=1)
    recapture = np.packbits((rows & 2) != 0, axis=1)
    keys = np.concatenate([danger, recapture],axis=1)
    order = sorted(range(len(rows)), key=lambda i: keys[i].tobytes())
    offset = rng.randrange(len(rows))
    return [order[(j*len(rows)+offset)//count] for j in range(count)]


def reference(board, menu):
    from referee import fow_moves
    legal = {m.uci():m for m in fow_moves(board)}
    result=[]
    side=board.turn
    for text in menu:
        if text not in legal:
            result.append(16)
            continue
        move=legal[text]
        took_piece=board.is_capture(move)
        board.push(move)
        try:
            if board.king(not side) is None:
                result.append(8)
                continue
            # Actual reply generation verifies geometry including castling and promotions.
            destinations={m.to_square for m in fow_moves(board) if board.is_capture(m)}
            exposed=board.king(side) in destinations
            result.append(int(exposed)+(4+2*int(move.to_square in destinations) if took_piece else 0))
        finally:
            board.pop()
    return result

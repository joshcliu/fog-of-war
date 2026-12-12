"""Private after-action board and last-sighting features for a ray hazard model."""
import chess
import numpy as np

SYMBOLS = "?-PNBRQKpnbrqk"
IDS = {c:i for i,c in enumerate(SYMBOLS)}
DIRECTIONS = ((1,0),(-1,0),(0,1),(0,-1),(1,1),(-1,1),(1,-1),(-1,-1))
FEATURE_CHANNELS = 2*len(SYMBOLS) + 4


class PrivateMemory:
    def __init__(self, white):
        self.white = white
        self.flip = 0 if white else 56
        self.ply = -1
        self.last = np.zeros(64, dtype=np.uint8)
        self.visible_at = np.full(64, -1,dtype=np.int32)

    def observe(self, view):
        self.ply += 1
        self.view = view
        text = view if self.white else view.swapcase()
        self.current = np.fromiter((IDS[text[i^self.flip]] for i in range(64)), np.uint8, count=64)
        seen = self.current != IDS["?"]
        self.last[seen] = self.current[seen]
        self.visible_at[seen] = self.ply
        self.age = np.where(self.visible_at < 0, 255, np.minimum(254,self.ply-self.visible_at)).astype(np.uint8)

    def encode(self, uci):
        move = chess.Move.from_uci(uci)
        src, dst = move.from_square^self.flip, move.to_square^self.flip
        board = self.current.copy()
        own, target = board[src], board[dst]
        assert IDS["P"] <= own <= IDS["K"] and target != IDS["?"]
        board[src] = IDS["-"]
        board[dst] = IDS[chess.piece_symbol(move.promotion).upper()] if move.promotion else own
        if own==IDS["K"] and abs(src-dst)==2:
            rook, middle = (7,5) if dst>src else (0,3)
            assert board[rook] == IDS["R"]
            board[rook], board[middle] = IDS["-"], IDS["R"]
        if own==IDS["P"] and src%8!=dst%8 and target==IDS["-"]:
            assert board[dst-8] == IDS["p"]
            board[dst-8] = IDS["-"]
        kings = np.flatnonzero(board==IDS["K"])
        assert len(kings)==1
        return np.stack((board, self.last, self.age)), np.array((src,dst,kings[0]),dtype=np.uint8)


def truth_labels(board, white):
    """Referee-only scorer, called after a legal counterfactual is applied."""
    own = board.king(white)
    attackers = list(board.attackers(not white, own))
    labels = np.zeros(10,dtype=np.uint8)
    labels[0] = bool(attackers)
    for sq in attackers:
        if board.piece_type_at(sq) in (chess.QUEEN,chess.ROOK,chess.BISHOP):
            k, a = (own,sq) if white else (own^56,sq^56)
            dx,dy = a%8-k%8, a//8-k//8
            direction = ((dx>0)-(dx<0),(dy>0)-(dy<0))
            labels[1+DIRECTIONS.index(direction)] = 1
        else:
            labels[9] = 1
    assert bool(labels[0]) == bool(labels[1:].any())
    return labels

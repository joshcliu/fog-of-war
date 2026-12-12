import numpy as np

START = "RNBQKBNRPPPPPPPP--------------------------------pppppppprnbqkbnr"

ALPHABET = "-PNBRQKpnbrqk?"

PIECES = "pnbrqk"

CURRENT = np.asarray([ALPHABET.index(chr(i)) if chr(i) in ALPHABET else 255 for i in range(128)],np.uint8)

ENEMY = np.asarray([1+PIECES.index(chr(i)) if chr(i) in PIECES else 0 for i in range(128)],np.uint8)

def canonical(view, white):
    if not white:
        view = "".join(view[i:i+8] for i in range(56,-1,-8)).swapcase()
    return np.frombuffer(view.encode("ascii"),np.uint8)

class Sightings:
    def __init__(self):
        initial = ENEMY[canonical(START,True)]
        self.last = initial.copy()
        self.stamp = np.zeros(64, np.int16)
        self.piece_stamp = np.full((6,64), -200, np.int16)
        for piece in range(1,7):
            self.piece_stamp[piece-1,initial==piece] = 0
        self.captures = np.zeros(6,np.uint8)
        self.last_move = np.zeros((2,64),np.uint8)

    def observe(self, view, ply, white):
        raw = canonical(view,white)
        self.current = CURRENT[raw]
        visible = self.current != 13
        enemy = ENEMY[raw]
        self.last[visible] = enemy[visible]
        self.stamp[visible] = ply
        for piece in range(1,7):
            self.piece_stamp[piece-1,enemy==piece] = ply

    def own_move(self,uci,white):
        def index(name):
            square = ord(name[0])-97+8*(int(name[1])-1)
            return square if white else square^56
        src,dst = index(uci[:2]),index(uci[2:4])
        target = int(self.current[dst])
        if 7<=target<=12:
            self.captures[target-7] += 1
        elif self.current[src]==1 and target==0 and src%8!=dst%8:
            self.captures[0] += 1
        self.last_move.fill(0)
        self.last_move[0,src]=1
        self.last_move[1,dst]=1

    def pack(self,ply):
        return np.vstack((self.current, self.last, np.minimum(ply-self.stamp,192),
                          np.minimum(ply-self.piece_stamp,192), self.last_move,
                          np.repeat(self.captures[:,None],64,axis=1),np.full(64,min(ply,192)))).astype(np.uint8)

"""Build features from a single private stream. Referee boards supply labels only."""
import gzip
import hashlib
import json
from pathlib import Path
import numpy as np
from benchmarks.v6_learned_root_prior.server import History
from research.belief_runtime import PrivateInventory
from research.belief_runtime_raw import RawMasks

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


def extract(task):
    g,plan = task
    raw = Path(g["path"]).read_bytes()
    if hashlib.sha256(raw).hexdigest()!=g["sha256"]:
        raise ValueError("replay digest changed: "+g["path"])
    frames = json.loads(gzip.decompress(raw))["frames"]
    test = g["split"] in ("opponents","openings")
    result = []
    for seat in g["seats"]:
        white = seat=="white"
        memory = Sightings()
        old = History(white,plan["old"]) if test else None
        offset = int(not white)
        limit = max(plan["testPlies"]) + offset if test else plan["maxTrainPly"]+offset
        for ply,frame in enumerate(frames[:-1]):
            if ply>limit:
                break
            if frame["ply"] != ply:
                raise ValueError("noncontiguous history")
            view = frame[seat]
            memory.observe(view,ply,white)
            if test:
                old.consume(view)
            own = ply%2==offset
            t = ply-offset
            sample = t in plan["testPlies"] if test else t>=8 and (t-8)%plan["trainEveryPlies"]==0
            if own and sample:
                x = memory.pack(ply)
                y = ENEMY[canonical(frame["board"],white)].copy()
                hidden = x[0]==13
                if (y==6).sum()!=1 or not np.array_equal(y[~hidden],np.maximum(x[0].astype(int)-6,0)[~hidden]):
                    raise ValueError("private/target orientation mismatch")
                record = dict(x=x,y=y,ply=ply,side=seat)
                if test:
                    facts = PrivateInventory(white,ply,16-len(old.captures),tuple(old.captures))
                    mask = RawMasks(old.model.features,facts)
                    if (int(y.sum()>0)!=1 or (y>0).sum()!=facts.enemy_total or
                            mask.remaining!=int(((y>0)&hidden).sum()) or len(old.captures)!=memory.captures.sum()):
                        raise ValueError("private inventory mismatch")
                    row = [mask.known, mask.hidden, mask.remaining, mask.kings, mask.slots, mask.required, mask.empty, mask.enemy]
                    record.update(h=old.model.hidden[0].copy(),s=old.model.spatial.copy(),cons=row)
                result.append(record)
            if own and ply<limit:
                move = frames[ply+1]["move"]
                memory.own_move(move,white)
                if test:
                    old.consume(move)
    return result

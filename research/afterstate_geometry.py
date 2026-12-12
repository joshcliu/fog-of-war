"""Score private move consequences using lines from the moved piece and its king."""
from pathlib import Path
import numpy as np

from research.private_action_returns import History, SQUARES
from research.full_menu_player import ALPHABET

# An eighth cell supplies an explicit edge even on an unobstructed seven-square ray.
RAYS = np.pad(SQUARES, ((0,0),(0,0),(0,1)),constant_values=64)
DIST = np.arange(8)
CONTEXT_SIZE = 2*384 + 6*14 + 5 + 8


def projections(history, moves):
    flip = 0 if history.white else 56
    source = np.asarray([m.from_square^flip for m in moves])
    dest = np.asarray([m.to_square^flip for m in moves])
    promote = np.asarray([m.promotion-1 if m.promotion else 0 for m in moves])
    pieces = history.view[source]
    n = len(moves)
    idx = np.arange(n)
    assert np.all((2<=pieces)&(pieces<=7))
    before = np.broadcast_to(np.r_[history.view,np.uint8(14)],(n,65))
    after = before.copy()
    after[idx,source] = 1
    after[idx,dest] = np.where(promote,promote+2,pieces)
    castles = (pieces==7)&(abs(source-dest)==2)
    short = dest[castles]>source[castles]
    after[idx[castles], np.where(short,7,0)] = 1
    after[idx[castles], np.where(short,5,3)] = 5
    ep = (pieces==2)&(source%8!=dest%8)&(before[idx,dest]==1)
    after[idx[ep], dest[ep]-8] = 1
    king, = np.flatnonzero(history.view==7)
    anchors = np.column_stack((dest,np.where(pieces==7,dest,king)))
    roles = pieces.astype(np.int32)-2
    context = np.column_stack((roles*64+source,384+roles*64+dest,768+roles*14+history.view[dest],
                               852+promote,np.full(n,857+min(7,history.ply//16)))).astype(np.int16)
    return context, anchors, before, after


def relations(history, anchors, board):
    rays = RAYS[anchors]
    cells = board[np.arange(len(board))[:,None,None,None],rays]
    hit_index = (cells>1).argmax(-1)
    block = np.take_along_axis(cells,hit_index[...,None],axis=-1)[...,0]
    assert np.all(block>1)
    obscured = (cells==0)&(DIST<hit_index[...,None])
    last = history.memory[rays]
    age = history.ply-history.seen[rays]
    remembered = obscured & (last>=8)
    first = remembered.argmax(-1)[...,None]
    symbol = np.take_along_axis(last, first,-1)[...,0].astype(int)
    since = np.take_along_axis(age,first,-1)[...,0]
    recent = (since>2).astype(int) + (since>8) + (since>32)
    memory = np.where(remembered.any(-1),1+(symbol-8)*4+recent,0)
    return np.stack((block*8+hit_index,obscured.sum(-1)*25+memory),axis=-1).astype(np.uint8).reshape(len(board),32,2)


def certain_loss(lines):
    geometry = lines[:,16:,0]
    symbol, step = geometry//8, geometry%8
    direction = np.arange(16)[None,:]
    rook = ((direction<8)&(direction%2==0)) & ((symbol==11)|(symbol==12))
    bishop = ((direction<8)&(direction%2==1)) & ((symbol==10)|(symbol==12))
    pawn = ((direction==1)|(direction==7)) & (step==0) & (symbol==8)
    king = (direction<8)&(step==0)&(symbol==13)
    knight = (direction>=8)&(symbol==9)
    # A blocker reached through unseen squares cannot certify a clear attack.
    return ((rook|bishop|pawn|king|knight)&(lines[:,16:,1]//25==0)).any(1)


class GeometryModel:
    def __init__(self, path):
        with np.load(Path(path),allow_pickle=False) as f:
            self.w={k:f[k] for k in f.files}
        self.projected=bool(self.w["projected"])
        self.joint=bool(self.w["joint"])

    def heads(self, ctx, lines):
        w=self.w
        a=w["actions.weight"][ctx].reshape(len(ctx),-1)
        rays=np.concatenate((w["block.weight"][lines[:,:,0]],w["memory.weight"][lines[:,:,1]]),axis=-1)
        hidden=np.maximum(0.,np.column_stack((a,rays.reshape(len(ctx),-1))) @ w["hidden.weight"].T + w["hidden.bias"])
        return hidden @ w["out.weight"].T + w["out.bias"]

    def rank(self, heads):
        return heads[:,0]-np.logaddexp(0.,heads[:,1]) if self.joint else heads[:,0]


class GeometrySeat:
    def __init__(self,white,model,seed):
        self.history=History(white)
        self.model=model
        self.rng=np.random.default_rng(seed)

    def choose(self):
        h=self.history
        moves=sorted(h.tracker.legal_moves(),key=lambda m:m.uci())
        ctx,anchors,before,after=projections(h,moves)
        projected=relations(h,anchors,after)
        lines=projected if self.model.projected else relations(h,anchors,before)
        ranks=self.model.rank(self.model.heads(ctx,lines))
        assert np.isfinite(ranks).all()
        allowed=np.flatnonzero(~certain_loss(projected))
        if not len(allowed):
            allowed=np.arange(len(moves))
        order=allowed[np.argsort(-ranks[allowed],kind="stable")[:3]]
        mass=np.array([.80,.14,.06])[:len(order)]
        return moves[self.rng.choice(order,p=mass/mass.sum())],moves

"""Score complete compatible worlds from the private view, sightings and board geometry."""
import math
import chess
import numpy as np


class Features:
    def __init__(self, memory):
        self.white = memory.white
        self.hidden = [s for s,v in enumerate(memory.view) if v=="?"]
        self.latent = sum(1 << s for s in self.hidden)
        self.early = math.exp(-memory.ply / 35.)
        self.memory = {}
        for t in chess.PIECE_TYPES:
            c = chess.piece_symbol(t)
            enemy = c if self.white else c.upper()
            old = [s for s in chess.SQUARES if memory.pieces[s] == enemy]
            for sq in self.hidden:
                age = memory.ply - memory.seen[sq]
                same = memory.pieces[sq] == enemy
                self.memory[t,sq] = (
                    max((math.exp(-(memory.ply-memory.seen[s])/20.-chess.square_distance(s,sq)/2.)
                         for s in old), default=0.),
                    math.exp(-age/8.)*same if memory.seen[sq]>=0 else 0.,
                    math.exp(-age/8.)*(not same) if memory.seen[sq]>=0 else 0.,
                )

    def vector(self, board):
        features=[]
        enemy=not self.white
        ours=board.occupied_co[self.white]
        major=ours & (board.queens | board.rooks)
        for t in chess.PIECE_TYPES:
            values=[0.]*10
            for s in chess.scan_forward(self.latent & board.pieces_mask(t,enemy)):
                rank=chess.square_rank(s) if enemy else 7-chess.square_rank(s)
                targets=board.attacks_mask(s)
                values[0]+=1
                values[1]+=rank/7.
                values[2]+=self.early*bool(chess.BB_SQUARES[s] & HOME[enemy,t])
                values[3]+=int(bool(board.attackers_mask(enemy,s)))
                values[4]+=int(bool(targets & major))
                values[5]+=int(bool(targets & board.kings & ours))
                values[6]+=chess.popcount(targets & ours)/4
                for i,x in enumerate(self.memory[t,s],7):
                    values[i]+=x
            features.extend(values)
        return features


HOME={(side,t):chess.Board().pieces_mask(t,side) for side in chess.COLORS for t in chess.PIECE_TYPES}


def fit(games):
    groups, weights=[],[]
    for game in games:
        data=game["fit"]
        if not data:
            continue
        for x in data:
            a=np.asarray(x,dtype=float)
            groups.append(a-a.mean(axis=0))
            weights.append(1/len(data))
    sizes=np.array([len(g) for g in groups])
    starts=np.r_[0,np.cumsum(sizes)[:-1]]
    ids=np.repeat(np.arange(len(groups)),sizes)
    w=np.asarray(weights); w/=w.sum()
    x=np.concatenate(groups)
    scale=np.sqrt((w[ids]/sizes[ids])@(x*x)).clip(.05)
    x/=scale
    beta=np.zeros(x.shape[1]); m=beta.copy();v=beta.copy()
    for step in range(1,161):
        z=x@beta
        mass=np.exp(z-np.maximum.reduceat(z,starts)[ids])
        mass/=np.add.reduceat(mass,starts)[ids]
        mass[starts]-=1.
        grad=x.T@(w[ids]*mass)+.05*beta
        m=.9*m+.1*grad;v=.999*v+.001*grad*grad
        beta-=.02*(m/(1-.9**step))/(np.sqrt(v/(1-.999**step))+1e-8)
    return dict(scale=scale.tolist(),coefficients=beta.tolist(),turns=len(groups),games=sum(bool(g["fit"]) for g in games))


def weights(x,model):
    z=(np.asarray(x)/model["scale"])@model["coefficients"]
    w=np.exp(z-z.max())
    return .9*w/w.sum()+.1/len(w)

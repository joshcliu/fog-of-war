"""Portable policy inference from one player's current spatial posterior and legal actions."""
from pathlib import Path
import numpy as np

from research.terminal_plan_player import distribution

COORD = np.stack(np.broadcast_arrays(np.arange(8)[None,:]/3.5-1.,np.arange(8)[:,None]/3.5-1.)).astype(np.float32)


def planes(tracker):
    sight = np.eye(14,dtype=np.float32)[tracker.previous].T.reshape(14,8,8)
    mass = tracker.mass.T.reshape(7,8,8).astype(np.float32)
    return np.concatenate((sight,mass,COORD))


def actions(view,moves,white):
    flip = 0 if white else 56
    return np.array([[m.from_square^flip,m.to_square^flip,int(view[m.from_square^flip])-2,m.promotion or 0]
                     for m in moves],dtype=np.int64)


def priors(history, encoder, w, moves):
    menu = history.menu(moves,encoder)
    eligible = np.flatnonzero(~menu.certain)
    if not len(eligible):
        eligible = np.arange(len(moves))
    state = encoder.states(history.view,history.memory[:64],True,history.ply)[0]
    mix = distribution(w["mix.weight"] @ state + w["mix.bias"])
    hidden = np.maximum(0.,menu.features[eligible] @ w["hidden.weight"].T + w["hidden.bias"])
    logits = hidden @ w["scores.weight"].T + w["scores.bias"] + menu.prior[eligible,None]
    probs = np.stack([distribution(v) for v in logits.T])
    return eligible, mix, probs


class SpatialPolicy:
    def __init__(self,path):
        with np.load(Path(path),allow_pickle=False) as data:
            self.w = {k:data[k] for k in data.files}

    def values(self,board,offer):
        w = self.w
        x = board.transpose(1,2,0)
        for key in ("first","second"):
            padded = np.pad(x,((1,1),(1,1),(0,0)))
            kernel = w[key+".weight"]
            result = np.broadcast_to(w[key+".bias"],(8,8,len(kernel))).copy()
            for y in range(3):
                for z in range(3):
                    result += padded[y:y+8,z:z+8] @ kernel[:,:,y,z].T
            x = np.maximum(0.,result)
        cells = x.reshape(64,-1)
        global_state = np.broadcast_to(np.concatenate((cells.mean(0),cells.max(0))),(len(offer),48))
        fr,to,role,promotion = offer.T
        encoded = np.column_stack((cells[fr],cells[to],global_state,w["role.weight"][role],w["promo.weight"][promotion]))
        hidden = np.maximum(0.,encoded @ w["joint.weight"].T+w["joint.bias"])
        return hidden @ w["out.weight"].T + w["out.bias"]

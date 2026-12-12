"""Private opponent probabilities and expected points after every observable reply."""
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from types import SimpleNamespace

import chess
import numpy as np
from referee import fow_moves, observation, outcome, position_key
from research.afterstate_geometry import certain_loss, projections, relations
from research.full_menu_player import private_view


EMPTY = np.zeros(65, dtype=np.uint8)
SQUARE = np.arange(64)
QUADRANT = (SQUARE % 8 >= 4).astype(int) + 2 * (SQUARE // 8 >= 4)
MATERIAL = np.array([0, 0, 1, 3, 3, 5, 9, 0, -1, -3, -3, -5, -9, 0])
REPLY_FEATURES = 300


@lru_cache(maxsize=65536)
def parse(uci):
    return chess.Move.from_uci(uci)


def move_keys(view, white, menu, ply):
    oriented = private_view(view, white)
    moves = [parse(m) for m in menu]
    h = SimpleNamespace(white=white, view=oriented, ply=ply, memory=EMPTY, seen=EMPTY)
    _, anchors, _, after = projections(h, moves)
    danger = certain_loss(relations(h, anchors, after)).astype(int)
    flip = 0 if white else 56
    src = np.array([m.from_square ^ flip for m in moves])
    dst = np.array([m.to_square ^ flip for m in moves])
    role = oriented[src].astype(int)-2
    assert np.all((0 <= role) & (role <= 5))
    victim = np.maximum(0, oriented[dst].astype(int)-7)
    ep = (role==0) & (src%8!=dst%8) & (oriented[dst]==1)
    victim[ep] = 1
    dr = np.sign(dst//8-src//8)+1
    distance = np.maximum(abs(dst%8-src%8), abs(dst//8-src//8))
    promo = np.array([m.promotion or 0 for m in moves])
    # Disjoint feature groups allow a shared weight per interaction.
    return np.stack((role*7+victim, 42+role*3+dr, 60+role*8+distance,
                     108+role*4+QUADRANT[src], 132+role*4+QUADRANT[dst],
                     156+promo, 164+danger, 166+danger*7+victim,
                     180+min(7,ply//16)*7+victim), axis=1)


@dataclass
class Sightings:
    memory: np.ndarray
    seen: np.ndarray
    ply: int = -1

    @classmethod
    def initial(cls):
        return cls(np.zeros(64,dtype=np.uint8), np.full(64,-1000,dtype=np.int32))

    def updated(self, view):
        visible = view != 0
        return Sightings(np.where(visible,view,self.memory), np.where(visible,self.ply+1,self.seen), self.ply+1)


def private_features(view, state):
    """Current certified squares and older enemy sightings, oriented to our seat."""
    stale = (view==0) & (state.memory>=8)
    age = np.maximum(0, state.ply-state.seen)
    fresh = np.exp(-age/8.) * stale
    now = np.bincount(QUADRANT*14+view,minlength=56)
    memory = np.bincount(QUADRANT*14+state.memory,weights=fresh,minlength=56)
    king, = np.flatnonzero(view==7)
    enemy_king = (view==13)
    return np.concatenate((now/8.,memory/4., (SQUARE==king), enemy_king,
                [MATERIAL[view].sum()/20., fresh.sum()/8., min(state.ply,256)/128.,
                 np.sum(view==0)/64.], (np.arange(8)==min(7,state.ply//16))))


class NativeResponseModel:
    def __init__(self, path, prior):
        with np.load(Path(path),allow_pickle=False) as data:
            self.reply_weights = data["reply"]
            self.value_weights = data["value"]
            self.center = data["center"]
            self.scale = data["scale"]
        self.prior = prior

    def replies(self, view, white, menu, ply):
        public = self.prior.probabilities(view, menu, white, ply)
        base = np.array([public[a] for a in menu])
        assert np.isclose(base.sum(),1) and np.all(base>0)
        keys = move_keys(view,white,menu,ply)
        logits = np.log(base) + self.reply_weights[keys].sum(axis=1)
        unnormalized = np.exp(logits-logits.max())
        return base, unnormalized / unnormalized.sum()

    def values(self, features):
        log_odds = ((features-self.center)/self.scale) @ self.value_weights[1:] + self.value_weights[0]
        return 1/(1+np.exp(-np.clip(log_odds,-40,40)))


def payoff(board, counts, side):
    end = outcome(board,counts)
    if end is None:
        return None
    return .5 if end[0]=="1/2-1/2" else float((end[0]=="1-0")==side)


def search(worlds, actions, state, side, model, rng):
    """Evaluate legal root actions with response probabilities shared at equal opponent views."""
    if not len(worlds) or not len(actions):
        raise ValueError("Search requires a nonempty belief and root action menu")
    totals = np.zeros((3,len(actions)))
    priors = {}
    mean_reply_mass = {}
    branches = 0
    for world in worlds:
        assert world.turn==side
        common_q = rng.random()
        for idx,action in enumerate(actions):
            b = world.copy(stack=False)
            b.push(parse(action))
            counts = Counter((position_key(world),position_key(b)))
            terminal = payoff(b,counts,side)
            if terminal is not None:
                totals[:,idx] += terminal
                continue
            after = state.updated(private_view(observation(b,side),side))
            other_view = observation(b,not side)
            moves = tuple(sorted(m.uci() for m in fow_moves(b)))
            key = other_view,moves
            if key not in priors:
                priors[key] = model.replies(other_view, not side, moves, state.ply+1)
            base,fitted = priors[key]
            leaves = np.empty(len(moves))
            pending = []
            features = []
            for i,move in enumerate(moves):
                b.push(parse(move))
                k = position_key(b)
                counts[k] += 1
                end = payoff(b,counts,side)
                if end is None:
                    now = private_view(observation(b,side),side)
                    features.append(private_features(now,after.updated(now)))
                    pending.append(i)
                else:
                    leaves[i] = end
                counts[k] -= 1
                b.pop()
            if pending:
                leaves[pending] = model.values(np.asarray(features))
            assert np.isfinite(leaves).all() and np.all((leaves>=0)&(leaves<=1))
            index = min(len(moves)-1,np.searchsorted(fitted.cumsum(),common_q,side="right"))
            totals[:,idx] += [base@leaves, fitted@leaves, leaves[index]]
            for m,x,y in zip(moves,base,fitted,strict=True):
                key = (action,m)
                if key not in mean_reply_mass:
                    mean_reply_mass[key] = np.zeros(2)
                mean_reply_mass[key] += [x,y]
            branches += len(moves)
    return totals/len(worlds), {a:{m:(p/len(worlds)).tolist() for (first,m),p in mean_reply_mass.items()
                                 if first==a} for a in actions}, branches

"""Private action valuation with explicit immediate-loss and continuation predictions."""
from dataclasses import dataclass
from pathlib import Path
import json
import numpy as np
from research.full_menu_player import ALPHABET, Player, move_features, private_view
from research.private_attack_map import ray

# Actor is always represented as White. A sentinel square terminates shorter rays.
SQUARES = np.full((64,16,7),64,dtype=np.uint8)
THREATS = np.zeros((64,16,7),dtype=np.int32)
for square in range(64):
    for lane in range(16):
        for step, (target, compatible) in enumerate(ray(square,lane)):
            SQUARES[square,lane,step] = target
            THREATS[square,lane,step] = sum(1 << ALPHABET.index(c) for c in compatible)

@dataclass
class ActionMenu:
    features: np.ndarray
    prior: np.ndarray
    certain: np.ndarray
    possible: np.ndarray


class History:
    def __init__(self, white):
        from uniform_random import ObservationTracker
        self.white = white
        self.tracker = ObservationTracker(white)
        self.memory = np.zeros(65,dtype=np.uint8)
        self.seen = np.full(65,-1000,dtype=np.int32)
        self.ply = -1

    def observe(self,text):
        self.tracker.observe(text)
        self.ply += 1
        self.view = private_view(text,self.white)
        visible = np.flatnonzero(self.view)
        self.memory[visible] = self.view[visible]
        self.seen[visible] = self.ply

    def menu(self,moves,prior):
        flip = 0 if self.white else 56
        fr = np.array([m.from_square ^ flip for m in moves])
        to = np.array([m.to_square ^ flip for m in moves])
        promo = np.array([m.promotion - 1 if m.promotion else 0 for m in moves])
        n = len(moves)
        keys = move_features(self.view,fr,to,promo)
        state = prior.states(self.view,self.memory[:64],True,self.ply)[0]
        logits = prior.policy(state,keys)
        logp = logits - np.logaddexp.reduce(logits)
        action = prior.w['moves'][keys].sum(1)
        # Apply only consequences known from our own move. Newly exposed squares
        # retain '?'. The referee never supplies a hypothetical observation here.
        projected = np.broadcast_to(np.append(self.view,np.uint8(2)),(n,65)).copy()
        moved = self.view[fr]
        idx = np.arange(n)
        projected[idx,fr] = 1
        projected[idx,to] = np.where(promo>0,promo+2,moved)
        castle = (moved==7) & (np.abs(to-fr)==2)
        projected[idx[castle],np.where(to[castle]>fr[castle],7,0)] = 1
        projected[idx[castle],np.where(to[castle]>fr[castle],5,3)] = 5
        ep = (moved==2)&(fr%8!=to%8)&(self.view[to]==1)
        projected[idx[ep],to[ep]-8] = 1
        king, = np.flatnonzero(self.view==7)
        king_after = np.where(moved==7,to,king)
        squares = SQUARES[king_after]
        positions = projected[idx[:,None,None],squares]
        occupied = positions>1
        first = occupied.cumsum(-1) - occupied == 0
        fog = (positions==0)&first
        valid = THREATS[king_after]
        compatible = ((valid >> positions)&1).astype(bool)
        visible_attack = (compatible&first).any(-1)
        hidden = fog.sum(-1)
        certain = (visible_attack & (hidden==0)).any(-1)
        possible = (visible_attack | (hidden>0)).any(-1)
        old = self.memory[squares]
        age = self.ply - self.seen[squares]
        age_weight = 1/(1+np.minimum(age,1000)/4)
        stale_attacker = (((valid>>old)&1)!=0)&fog
        direction = np.stack((visible_attack,hidden/7,1/(1+hidden),
                       (stale_attacker*age_weight).max(-1),
                       (fog*(old>1)*age_weight).max(-1),
                       (fog*(old==1)*age_weight).max(-1)),axis=-1).reshape(n,-1)
        features = np.column_stack((np.broadcast_to(state,(n,len(state))),action,direction)).astype(np.float32)
        return ActionMenu(features,logp,certain,possible)


class Returns:
    def __init__(self,path):
        self.w = {k:np.asarray(v,dtype=np.float32) for k,v in json.loads(Path(path).read_text()).items()}

    def predictions(self,menu):
        w = self.w
        hidden = np.maximum(0,menu.features @ w['shared.weight'].T+w['shared.bias'])
        logits = hidden @ w['out.weight'].T + w['out.bias']
        risk, continuation, direct = (1/(1+np.exp(-np.clip(logits,-40,40)))).T
        risk = np.where(menu.certain,1.,np.where(menu.possible,risk,0.))
        return risk, (1-risk)*continuation, direct

    def choices(self,menu):
        _,factored,direct = self.predictions(menu)
        return {key:int(np.argmax(v)) for key,v in (
            ('prior',menu.prior),('direct',direct+.05*menu.prior),('factored',factored+.05*menu.prior))}

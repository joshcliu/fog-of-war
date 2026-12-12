"""Decide using a bounded proof of incompatible defenses; a partial proof never selects a pair."""
from hashlib import sha256
from itertools import combinations
from time import monotonic
from referee import FowBoard, fow_moves, observation, position_key
from benchmarks.position_leverage.hidden_defenses import offers


class Deadline(Exception):
    pass


class World:
    def __init__(self, fen, view, legal):
        self.root=FowBoard(fen)
        self.acting=self.root.turn
        if observation(self.root,self.acting)!=view or {m.uci() for m in fow_moves(self.root)}!=legal:
            raise ValueError("Inconsistent root view or menu")
        self.children={}
        self.safety={}

    def child(self,action):
        if action not in self.children:
            b=self.root.copy(stack=False)
            b.push_uci(action)
            side=b.turn
            if b.king(side) is None or b.is_attacked_by(side,b.king(self.acting)):
                child=None
            else:
                child=b,observation(b,side),{m.uci():m for m in fow_moves(b)}
            self.children[action]=child
        return self.children[action]

    def safe(self,action,reply):
        key=action,reply
        if key not in self.safety:
            b,_,menu=self.children[action]
            b.push(menu[reply])
            self.safety[key]=b.king(self.acting) is None or not b.is_attacked_by(self.acting,b.king(not self.acting))
            b.pop()
        return self.safety[key]

    def certified(self,pair,end):
        if monotonic()>=end:
            raise Deadline
        a,b=pair
        left=self.child(a)
        right=self.child(b)
        if left is None or right is None or left[1]!=right[1] or not left[2] or left[2].keys()!=right[2].keys():
            return False
        has_left=has_right=False
        for reply in left[2]:
            if monotonic()>=end:
                raise Deadline
            sa=self.safe(a,reply)
            sb=self.safe(b,reply)
            if sa and sb:
                return False
            has_left|=sa
            has_right|=sb
        return has_left and has_right


def select(row, view, legal, deadline):
    """Return the fully certified first eligible pair or retain the native move."""
    moves=offers(row)
    if len(moves)<2:
        return None,"ineligible"
    roots=sorted(set(row["roots"]),key=lambda s:sha256(("mixed-king-defense-v1|"+s).encode()).digest())
    if not 4<=len(roots)<=32:
        return None,"ineligible"
    if monotonic()>=deadline:
        return None,"deadline"
    keys={position_key(FowBoard(fen)) for fen in roots}
    if len(keys)!=len(roots):
        return None,"ineligible"
    legal=set(legal)
    worlds={}
    try:
        def check(i,pair):
            if monotonic()>=deadline:
                raise Deadline
            if i not in worlds:
                worlds[i]=World(roots[i],view,legal)
            return worlds[i].certified(pair,deadline)
        threshold=(len(roots)+3)//4
        for pair in sorted(combinations(moves,2)):
            votes=sum(check(i,pair) for i in range(4))
            if votes==0:
                continue
            for i in range(4,len(roots)):
                if votes>=threshold or votes+len(roots)-i<threshold:
                    break
                votes+=check(i,pair)
            if votes>=threshold and monotonic()<deadline:
                return pair,"certified"
        return None,"deadline" if monotonic()>=deadline else "completed"
    except Deadline:
        return None,"deadline"

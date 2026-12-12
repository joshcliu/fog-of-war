"""Search a target-specific opening policy over the challenger's private histories."""
import hashlib
import math

NATIVE='@native'


class OpeningPolicy:
    def __init__(self, seat, tree, frozen=None):
        self.state=hashlib.sha256(('v7-opening-v1/'+seat).encode()).digest()
        self.tree=tree
        self.frozen=frozen
        self.path=[]
        self.expanded=False
        self.decisions=[]

    def choose(self, views, previous, turn, native, menu):
        self.state=hashlib.sha256(self.state + ('|'+previous+'|'+'|'.join(views)).encode()).digest()
        if turn>6 or not menu or native not in menu:
            return native
        key=self.state.hex()
        if self.frozen is not None:
            move=self.frozen.get(key)
            choice=move if move in menu else native
            self.decisions.append((turn,key,native,choice))
            return choice
        if self.expanded:
            return native
        table=self.tree.setdefault(key,{})
        visits=sum(x[0] for x in table.values())
        # Widen toward all legal moves as visits accumulate. Solver and board
        # values rank alternatives. Distant gambits can enter through widening.
        ranked=sorted(menu,key=lambda m:(-(menu[m][0]+menu[m][1])/2,m))
        width=min(len(ranked),2+math.isqrt(visits//4))
        options=[NATIVE]+ranked[:width]
        for action in options:
            if action not in table:
                table[action]=[0,0.]
        def priority(action):
            n,total=table[action]
            return float('inf') if n==0 else total/n+.8*math.sqrt(math.log(visits+1)/n)
        action=max(options,key=priority)
        if table[action][0]==0:
            self.expanded=True
        self.path.append((key,action))
        choice=native if action==NATIVE else action
        self.decisions.append((turn,key,native,choice))
        return choice

    def update(self, points):
        for k,a in self.path:
            cell=self.tree[k][a]
            cell[0]+=1;cell[1]+=points


def freeze(tree):
    table={}
    for k,actions in tree.items():
        base=actions.get(NATIVE)
        if not base or base[0]<4:
            continue
        def estimate(a):
            n,total=actions[a]
            return (total+2)/(n+4)
        eligible=[a for a,(n,_) in actions.items() if a!=NATIVE and n>=4 and estimate(a)>=estimate(NATIVE)+.08]
        if eligible:
            table[k]=min(eligible,key=lambda a:(-estimate(a),a))
    return table

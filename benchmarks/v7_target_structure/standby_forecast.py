"""Estimate the next v7 reply mode from the challenger's own private sight stream."""
from collections import defaultdict, deque


class PrivatePressure:
    def __init__(self, white):
        self.enemy = set('pnbrqk' if white else 'PNBRQK')
        self.last = deque(maxlen=6)

    def features(self, turn, views):
        current = views[-1]
        assert all(len(v)==64 for v in views)
        before = views[0]
        changed = [i for i,(a,b) in enumerate(zip(before,current)) if a!=b]
        # Both sightings are ours. Where visibility changes, a disappearing
        # enemy symbol by itself does not establish an enemy piece moved.
        origins = [i for i in changed if before[i] in self.enemy and current[i]=='-']
        arrivals = [i for i in changed if before[i]!='?' and current[i] in self.enemy]
        step = None
        if len(origins)==len(arrivals)==1 and before[origins[0]]==current[arrivals[0]]:
            step = (origins[0],arrivals[0],current[arrivals[0]])
        if len(views)==2:
            self.last.append((not changed,step))
        stationary = sum(unchanged for unchanged,_ in self.last)
        seen = [m for _,m in self.last if m]
        returned = any((b,a,piece) in seen[:i] for i,(a,b,piece) in enumerate(seen))
        own = sum(p not in self.enemy and p not in '-?' for p in current)
        phase = min(turn//10, 8)
        coarse = (phase, min(own//4,4))
        fine = (*coarse, min(stationary//2,3), returned, min(sum(p in self.enemy for p in current)//3,3))
        return coarse,fine


class ModeTable:
    def __init__(self):
        self.total = [0,0]
        self.coarse = defaultdict(lambda:[0,0])
        self.fine = defaultdict(lambda:[0,0])

    def record(self, features, backup):
        coarse,fine = features
        for c in (self.total,self.coarse[coarse],self.fine[fine]):
            c[0] += int(backup)
            c[1] += 1

    def predict(self, features):
        coarse,fine = features
        base = (self.total[0]+1)/(self.total[1]+2)
        yes,n = self.coarse.get(coarse,(0,0))
        reference = (yes+32*base)/(n+32)
        yes,n = self.fine.get(fine,(0,0))
        return reference,(yes+32*reference)/(n+32)

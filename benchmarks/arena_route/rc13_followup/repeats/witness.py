"""Recognize third occurrences using movements proved by one player's sightings."""
from collections import Counter, defaultdict
import gzip
import hashlib
import json
from pathlib import Path
import sys
import tarfile


def square(name):
    return ord(name[0])-97 + 8*(int(name[1])-1)


def belongs(man, white):
    return man.isalpha() and man.isupper() == white


class Witness:
    def __init__(self, white):
        self.white = white
        self.enemy_count = 16
        self.rights = {0, 7, 56, 63}
        self.relative = Counter()
        self.net = Counter()
        self.complete = Counter()
        self.own_was_double_push = False

    def reset_relative(self):
        self.net.clear()
        self.relative.clear()

    def observe(self, view):
        for corner in tuple(self.rights):
            white = corner<8
            king = 4 if white else 60
            if view[king] not in ('?', 'K' if white else 'k') or view[corner] not in ('?', 'R' if white else 'r'):
                self.rights.remove(corner)

    def placement(self, view):
        enemies = sum(belongs(p,not self.white) for p in view)
        if enemies > self.enemy_count:
            raise ValueError('More enemy pieces visible than survive')
        return view.replace('?','-') if enemies == self.enemy_count else None

    def record_after_own(self, view):
        self.observe(view)
        placement = self.placement(view)
        if placement and not self.rights and not self.own_was_double_push:
            self.complete[placement] += 1
        return placement

    def reversible(self, man, a, b):
        if man.lower() == 'p':
            return False
        if man.lower() == 'k':
            corners = {0,7} if man.isupper() else {56,63}
            if self.rights & corners or abs(a%8-b%8)>1:
                return False
        return not (man.lower()=='r' and a in self.rights)

    def displace(self, man, a, b):
        for sq, delta in ((a,-1),(b,1)):
            key = (man,sq)
            self.net[key] += delta
            if self.net[key]==0:
                del self.net[key]

    def opponent_turn(self, prev, now):
        # Both witnesses must be visible on both sides of this same opponent ply.
        departures = []
        arrivals = []
        captures_ours = False
        for i,(old,new) in enumerate(zip(prev,now)):
            if belongs(old,self.white) and old!=new:
                captures_ours = True
            if belongs(old,not self.white) and new=='-':
                departures.append(i)
            if old=='-' and belongs(new,not self.white):
                arrivals.append(i)
        certified = False
        if len(departures)==len(arrivals)==1 and not captures_ours:
            a,b=departures[0],arrivals[0]
            man=prev[a]
            # If only the rook displacement is visible, the king may have castled too.
            castle_rook = man.lower()=='r' and a in self.rights and (a,b) in ((0,3),(7,5),(56,59),(63,61))
            certified = (man==now[b] and self.reversible(man,a,b) and not castle_rook)
            if certified:
                self.displace(man,a,b)
        if not certified:
            self.reset_relative()
        self.observe(now)

    def choose(self, view, action):
        self.observe(view)
        a,b=square(action[:2]),square(action[2:4])
        man=view[a]
        if not belongs(man,self.white) or view[b]=='?':
            raise ValueError(('Impossible visible own action',action))
        placement = self.placement(view)
        capture = belongs(view[b],not self.white) or (man.lower()=='p' and a%8!=b%8)
        ordinary = not capture and self.reversible(man,a,b)
        alert = []
        if ordinary:
            self.displace(man,a,b)
            key = tuple(sorted(self.net.items()))
            if self.relative[key]>=2:
                alert.append('displacements')
            if placement and not self.rights:
                pieces=list(placement)
                pieces[a],pieces[b]='-',man
                if self.complete[''.join(pieces)]>=2:
                    alert.append('fullCensus')
        else:
            self.reset_relative()
            key=()
        self.own_was_double_push = man.lower()=='p' and abs(a-b)==16
        if not self.own_was_double_push:
            self.relative[key]+=1
        if capture:
            self.enemy_count-=1
        if man.lower()=='k':
            self.rights.difference_update({0,7} if self.white else {56,63})
        elif man.lower()=='r':
            self.rights.discard(a)
        return alert,placement


def review(game, color):
    frames=game['frames']
    side=int(color=='black')
    w=Witness(not side)
    checks=0
    positives=[]
    for i in range(side,len(frames)-1,2):
        if i:
            prev=frames[i-1][color]
            # On Black's first turn frame zero is before White's first move, not after a Black move.
            if i>1:
                placement=w.record_after_own(prev)
                if placement is not None:
                    if placement!=frames[i-1]['board']: raise ValueError('Invalid historical complete board')
                    checks+=1
            else:
                w.observe(prev)
            w.opponent_turn(prev,frames[i][color])
        alert,placement=w.choose(frames[i][color],frames[i+1]['move'])
        if placement is not None:
            if placement!=frames[i]['board']: raise ValueError('Invalid prospective complete board')
            checks+=1
        if alert:
            positives.append((i,alert))
    candidate_closed = game['reason']=='Threefold repetition' and (len(frames)-2)%2==side
    return positives,candidate_closed,len(frames)-2,checks


def games(sources,public):
    for path in sources:
        with tarfile.open(path) as tar:
            for member in tar:
                name=Path(member.name)
                if not member.isfile() or not member.name.endswith('.json.gz'):
                    continue
                if len(name.parts)==1 and name.name.startswith('A3-'):
                    group='A3-v10'
                elif name.parts[0].startswith('attack-confirm-') and name.name.startswith('A3-'):
                    group='A3-'+name.parts[0].split('-')[-1]
                elif name.parts[0].startswith('v11rc7-confirm-'):
                    group='RC7-'+name.parts[0].split('-')[-1]
                else:
                    continue
                g=json.loads(gzip.decompress(tar.extractfile(member).read()))
                yield group,name.name,g,'black' if name.name.endswith('-black.json.gz') else 'white'
    with gzip.open(public,'rt') as f:
        for line in f:
            g=json.loads(line)
            for color,b in g['players'].items():
                if b['name']=='Fogitos' and b['version']==10:
                    yield 'arena-v10',g['id'],g,color


def run(sources, public):
    scores=defaultdict(Counter)
    examples=[]
    seen=set()
    for group,ident,g,color in games(sources,public):
        if (group,ident) in seen:raise ValueError((group,ident))
        seen.add((group,ident))
        alerts,closed,last,checks=review(g,color)
        s=scores[group]
        s['games']+=1
        s['candidateClosedThreefold']+=int(closed)
        s['completePositionsChecked']+=checks
        for ply,methods in alerts:
            hit=closed and ply==last
            s['trueAlert' if hit else 'falseAlert']+=1
            examples.append(dict(group=group,id=ident,ply=ply,methods=methods,move=g['frames'][ply+1]['move'],correct=hit))
    expected={'A3-v10':200,'A3-v9':100,'A3-v8':100,'RC7-v10':179,'RC7-v9':70,'RC7-v8':96,'arena-v10':70}
    if {k:v['games'] for k,v in scores.items()}!=expected:
        raise ValueError(('Incomplete census',scores))
    rc7=sum((v for k,v in scores.items() if k.startswith('RC7-')),Counter())
    advance=all(v['falseAlert']==0 for v in scores.values()) and rc7['trueAlert']>=8 and scores['A3-v10']['trueAlert']>=5
    return dict(scores=scores,rc7=rc7,alerts=examples,advance=advance,
                inputs={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in [*sources,public]})


if __name__=='__main__':
    print(json.dumps(run([Path(s) for s in sys.argv[1:-1]],Path(sys.argv[-1])),indent=2))

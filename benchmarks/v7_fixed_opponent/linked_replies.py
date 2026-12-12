"""Bind hypothetical opponent IDs in the native search to complete private histories."""
from collections import defaultdict
import random

from benchmarks.v7_shadow_reply import forecast


def fen(board):
    return board.fen(en_passant='fen', promoted=True)


class Histories:
    def __init__(self, seat, sights, actions, particles, seed):
        self.seat, self.sights, self.actions = seat, sights, actions
        self.defender = seat == 'black'
        self.particles, self.seed = particles, seed
        self.anchors = {}

    def candidates(self, events, move, endpoint, menu):
        marker, suffix = events[0], events[1:]
        tag, _, anchor = marker.split(':', 2)
        if tag != 'fresh':
            raise ValueError('Unknown native history anchor')
        fields = anchor.split()
        ply = 2*(int(fields[5])-1) + int(fields[1]=='b')
        if ply > len(self.actions) or len(self.sights)!=len(self.actions)+1:
            raise ValueError('Anchor beyond the private history')
        if ply not in self.anchors:
            paths = forecast.reconstruct(self.seat,self.sights[:ply+1],self.actions[:ply],
                                         self.particles,self.seed)
            index = defaultdict(list)
            for path in paths:
                index[fen(path.board)].append(path)
            self.anchors[ply] = index
        paths = self.anchors[ply].get(anchor, [])
        if not paths:
            return []
        steps = []
        previous = None
        for event in suffix:
            kind, token = event.split(':',1)
            if kind=='a' and previous is None:
                previous=token
            elif kind=='o' and len(token)==64:
                steps.append((previous,token))
                previous=None
            else:
                raise ValueError('Malformed hypothetical opponent history')
        if previous is not None or ply+len(steps)!=len(self.sights):
            raise ValueError('Incomplete hypothetical opponent history')
        ours = self.actions+[move]
        # The acting seat's action sequence, defending actions, and anchor
        # specify the suffix board sequence. Prior repetitions can still differ.
        active=list(paths)
        for offset,(opposing_action,view) in enumerate(steps):
            j=ply+offset
            is_defender=active[0].board.turn==self.defender
            if is_defender!=(opposing_action is not None) or is_defender!=(ours[j] is None):
                raise ValueError('Action attributed to wrong seat')
            name=opposing_action if is_defender else ours[j]
            advanced=[]
            for path in active:
                legal={m.uci():m for m in forecast.referee.fow_moves(path.board)}
                if name not in legal:
                    continue
                child=forecast.successor(path,legal[name],self.defender,path.weight)
                if child is None or child.views[-1]!=view:
                    continue
                if j+1<len(self.sights) and forecast.referee.observation(child.board,not self.defender)!=self.sights[j+1]:
                    continue
                advanced.append(child)
            if not advanced:
                return []
            active=advanced
        return [p for p in active if fen(p.board)==endpoint
                and sorted(m.uci() for m in forecast.referee.fow_moves(p.board))==sorted(menu)]


def compare(readout, moves, histories, query, seed, limit):
    """Both choices start at the identical native root values and use the same leaves."""
    origin=readout['native']
    delta=origin[1]-origin[0]
    groups={}
    for row in readout['rows']:
        key=str(row['id'])
        group=groups.setdefault(key,dict(actions=row['actions'], native=row['policy'],
                                         weights=[0.]*len(row['actions']), rows=[]))
        if group['actions']!=row['actions'] or group['native']!=row['policy']:
            raise ValueError('Native information set has inconsistent strategy')
        group['rows'].append(row)
        sign=(1 if row['arm'] else -1)*row['mass']
        for i,v in enumerate(row['utility']):
            group['weights'][i]+=sign*v
    leverage=lambda g:max(g['weights'])-min(g['weights'])
    order=sorted(groups,key=lambda k:(-leverage(groups[k]),k))
    rng=random.Random(seed)
    cache={}
    applied=[]
    unsupported=0
    for key in order:
        g=groups[key]
        if leverage(g)<1e-10 or len(cache)>=limit:
            break
        # Equal native opponent IDs have identical suffixes. Retain every
        # distinct prefix transcript witnessed, with probability conditional on
        # its endpoint. Collapse equal inputs before sampling for the target.
        distribution=defaultdict(float)
        witnesses={}
        link_mass=defaultdict(float)
        for row in g['rows']:
            link_mass[row['arm'],row['fen']]+=row['mass']
        for (arm,endpoint),mass in link_mass.items():
            matched=histories.candidates(readout['paths'][key],moves[arm],endpoint,g['actions'])
            subtotal=sum(p.weight for p in matched)
            for p in matched:
                transcript=(p.views,p.own,tuple(g['actions']))
                distribution[transcript]+=mass*p.weight/subtotal
                witnesses[transcript]=p
        if not distribution:
            unsupported+=1
            continue
        selected=rng.choices(list(distribution),weights=list(distribution.values()),k=1)[0]
        if selected not in cache:
            cache[selected]=query(witnesses[selected],g['actions'])
        pi=cache[selected]
        if pi is None:
            continue
        if len(pi)!=len(g['actions']) or min(pi)<0 or abs(sum(pi)-1)>1e-7:
            raise ValueError('Invalid replayed defender policy')
        correction=sum(w*(p-q) for w,p,q in zip(g['weights'],pi,g['native'],strict=True))
        delta+=correction
        applied.append(dict(group=key,leverage=leverage(g),correction=correction,windows=len(distribution)))
    return dict(native=int(origin[1]>origin[0]+1e-9),target=int(delta>1e-9),
                nativeDelta=origin[1]-origin[0],targetDelta=delta,groups=len(groups),
                missing=unsupported,calls=len(cache),applied=applied)

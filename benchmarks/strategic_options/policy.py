"""Choose between immediate pressure and relocating the king, carrying the next private policy."""
from ctypes import CDLL, POINTER, Structure, byref, c_char, c_char_p, c_double, c_int
import json
import math
from time import monotonic


class Recommendation(Structure):
    _fields_ = [('first', c_char*65), ('second', c_char*65), ('move', c_char*6), ('mass', c_double)]


def strings(items):
    return (c_char_p*len(items))(*(s.encode() for s in items))


def valid_guard(row):
    guard = row.get('kingGuard') or {}
    return (row['source'] in ('search','search_checkpoint') and not row.get('error')
            and guard.get('completed') and (guard['endpoint'],guard['digest'])==(row['endpoint'],row['digest']))


def safe_menu(row):
    if not valid_guard(row):
        return []
    guard = row['kingGuard']
    counts = guard['counts']
    n = guard['worlds']
    if n < 1 or counts.get(row['move'],[0])[0]!=n:
        return []
    reference = counts[row['move']][1]
    return sorted(m for m,(seen,risk) in counts.items() if seen==n and risk<=reference)


class Options:
    def __init__(self, library, lookup, head):
        self.lib = CDLL(str(library))
        texts = POINTER(c_char_p)
        weights = POINTER(c_double)
        self.lib.options_profile.argtypes = [texts,c_int,c_char_p,texts,c_int,c_double,weights,POINTER(c_int)]
        self.lib.options_evaluate.argtypes = [texts,c_int,c_char_p,c_char_p,weights,weights,c_double,POINTER(Recommendation),
                                               c_int,POINTER(c_int),weights]
        self.lib.options_known.argtypes = [c_char_p,c_char_p]
        with open(lookup) as f:
            odds=json.load(f)
        with open(head) as f:
            params=json.load(f)
        if len(odds)!=4096 or params['alphabet']!='PNBRQKpnbrqk?-#' or len(params['weights'])!=1620:
            raise ValueError('incompatible private opponent policy')
        self.odds=(c_double*4096)(*map(math.log,odds))
        self.head=(c_double*1620)(*params['weights'])

    def profile(self, worlds, view, menu, end):
        values=(c_double*(3*len(menu)))()
        live=c_int()
        status=self.lib.options_profile(strings(worlds),len(worlds),view.encode(),strings(menu),len(menu),
                                        end-monotonic(),values,byref(live))
        if status<0:
            raise ValueError('invalid search roots or private shortlist menu')
        return ({m:list(values[3*i:3*i+3]) for i,m in enumerate(menu)} if status else None),live.value

    def evaluate(self, worlds, view, move, end):
        table=(Recommendation*(256*len(worlds)))()
        size=c_int()
        stats=(c_double*4)()
        status=self.lib.options_evaluate(strings(worlds),len(worlds),view.encode(),move.encode(),
                                         self.odds,self.head,end-monotonic(),table,len(table),byref(size),stats)
        if status<0:
            raise ValueError('invalid conditional search')
        if status!=1:
            return None,'deadline' if not status else 'empty common menu'
        policy={r.first.decode()+'|'+r.second.decode():[r.move.decode(),r.mass] for r in table[:size.value]}
        if len(policy)!=size.value or abs(sum(v[1] for v in policy.values())+stats[1]-1.)>1.e-8:
            raise ValueError('lost conditional probability mass')
        return dict(value=stats[0],terminal=stats[1],edges=int(stats[2]),live=int(stats[3]),byView=policy),'complete'

    def decide(self, row, view, end):
        native=row['move']
        info=dict(native=native,move=native,reason='ineligible')
        menu=safe_menu(row)
        side=row['ply']%2==0
        king='K' if side else 'k'
        square=lambda m: (ord(m[0])-97)+(int(m[1])-1)*8
        worlds=row['roots']
        if not (16<=row['ply']<=95 and 8<=len(worlds)<=32 and native in menu and king in view):
            return info,{}
        king_moves=[m for m in menu if view[square(m)]==king]
        attacks=[m for m in menu if view[square(m)]!=king]
        if not king_moves or not attacks or end-monotonic()<.025:
            return info,{}
        features,live=self.profile(worlds,view,menu,end)
        if features is None:return dict(info,reason='deadline'),{}
        if live<8:return dict(info,reason='low live supply'),{}
        def value(m):
            v=row['kingGuard']['values'].get(m)
            return v if v is not None and math.isfinite(v) else -2.
        attack=min(attacks,key=lambda m:(-features[m][1],features[m][2],-value(m),m))
        escape=min(king_moves,key=lambda m:(features[m][0],features[m][2],-value(m),m))
        a,e=features[attack],features[escape]
        info.update(attack=attack,escape=escape,profiles={m:features[m] for m in (native,attack,escape)},live=live)
        if a[1]<.125 or a[1]<=e[1] or a[0]+a[2]-e[0]-e[2]<.02:
            return dict(info,reason='no contrasting plans'),{}
        solved={}
        for m in dict.fromkeys([native,attack,escape]):
            item,reason=self.evaluate(worlds,view,m,end)
            if item is None:return dict(info,reason=reason),{}
            solved[m]=item
        chosen=max(solved,key=lambda m:solved[m]['value'])
        if solved[chosen]['value']-solved[native]['value']<.03:
            chosen=native
        info.update(move=chosen,reason='changed' if chosen!=native else 'ordinary preferred',
                    values={m:r['value'] for m,r in solved.items()},views={m:len(r['byView']) for m,r in solved.items()})
        return info,{m:r['byView'] for m,r in solved.items()}


class Player:
    def __init__(self, options):
        self.options=options
        self.pending=None

    def choose(self,row,prior_move,observations,end):
        start=monotonic()
        pending,self.pending=self.pending,None
        native=row['move']
        report=dict(native=native,move=native,reason='no fresh observations')
        if pending is not None:
            origin,move,policy=pending
            report['reason']='expired'
            if origin+2==row['endpoint']==row['ply'] and prior_move==move and len(observations)==2:
                mapped=policy.get('|'.join(observations))
                report['reason']='unseen observation' if not mapped else 'guard veto'
                if mapped and mapped[0] in safe_menu(row):
                    report.update(move=mapped[0],reason='used followup',mass=mapped[1])
        elif observations:
            report,tables=self.options.decide(row,observations[-1],end)
            if report['reason']=='changed':
                self.pending=(row['endpoint'],report['move'],tables[report['move']])
        report['seconds']=monotonic()-start
        return report

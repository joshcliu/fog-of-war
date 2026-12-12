"""Fit from private histories; calibrate on separate games; expose only prefix inputs."""
from collections import Counter, defaultdict
from hashlib import sha256
import json
from math import sqrt
from benchmarks.v8_head_to_head.forecast_audit import starts, suffix, technical, END
from benchmarks.v7_opening_clocks import branch_forecast as archive

TURNS=(2,4,6,8)


def decode(view,patch):
    out=list(view)
    if len(patch)%3:raise ValueError(patch)
    for i in range(0,len(patch),3):
        out[int(patch[i:i+2])]=patch[i+2]
    return ''.join(out)


def private_keys(side, events, turn, move):
    stream=sha256(side.encode())
    current=None
    for e in events:
        if len(e)==64:
            stream.update(e.encode())
            current=e
        else:
            stream.update(('/'+e+'/').encode())
    stream.update(('/'+move+'/').encode())
    return [(side,turn,move),(side,turn,move,current),(side,turn,move,stream.hexdigest())]


def fit(plan):
    levels={h:[defaultdict(Counter) for _ in range(3)] for h in (1,2)}
    paths, ids, seeds=set(),set(),set()
    def games(spec):
        folder,arm,count=spec
        rows=list(archive.linux_games(archive.ROOT/'results'/folder,arm))
        assert len(rows)==count
        return rows
    for s,g,digest in (r for spec in plan['training'] for r in games(spec)):
        if g['id'] in ids: raise ValueError('duplicate training seat')
        ids.add(g['id']);seeds.add(s['seed']);paths.add(archive.trajectory(g))
        for ply,keys in starts(g['frames'],s['color'],TURNS):
            for h,tables in levels.items():
                label=suffix(g['frames'],ply,s['color'],h,technical(g))
                if label is None: continue
                for k,table in zip(keys,tables):table[k][label]+=1
    def distribution(h,keys):
        p={}
        for k,t in zip(keys,levels[h]):
            counts=t.get(k,{}); n=sum(counts.values())
            if n:
                prior=4 if p else 0
                p={v:(counts.get(v,0)+prior*p.get(v,0))/(n+prior) for v in counts.keys()|p.keys()}
        ordered=sorted((v for v in p if v!=END),key=lambda v:(-p[v],v))
        return [(v,p[v]) for v in ordered[:3]],keys[-1] in levels[h][-1]
    calibration=defaultdict(Counter)
    for s,g,digest in games(plan['calibration']):
        assert g['id'] not in ids and s['seed'] not in seeds
        if archive.trajectory(g) in paths: continue
        for ply,keys in starts(g['frames'],s['color'],TURNS):
            for h in levels:
                label=suffix(g['frames'],ply,s['color'],h,technical(g))
                if label is None:continue
                ranked,seen=distribution(h,keys)
                for rank,(v,_) in enumerate(ranked):
                    c=calibration[(h,seen,rank)]
                    c['hit']+=v==label;c['n']+=1
    rows={}
    # Compile every observed contextual key. Runtime looks up history, then view, then action.
    # Include view rows that correctly inherit a prior when full history is novel.
    for h,tables in levels.items():
        for level in (0,1,2):
            for key in tables[level]:
                # The view of an exact training history is reconstructed by the caller mapping below.
                if level==2: continue
                keys=[key[:3],key if level else (),()]
                ranked,seen=distribution(h,keys)
                rows[json.dumps([h,level,*key],separators=(',',':'))]=calibrated(h,ranked,seen,calibration)
    for spec in plan['training']:
        for s,g,_ in games(spec):
            for _,keys in starts(g['frames'],s['color'],TURNS):
                for h in levels:
                    ranked,seen=distribution(h,keys)
                    if seen:
                        key=json.dumps([h,2,*keys[2]],separators=(',',':'))
                        rows[key]=calibrated(h,ranked,seen,calibration)
    return dict(rows=rows,trainingGames=len(ids),calibration={str(k):dict(v) for k,v in calibration.items()})


def calibrated(h,ranked,seen,calibration):
    if h==2 and not seen:return []
    result=[]
    for rank,(v,prob) in enumerate(ranked):
        c=calibration[(h,seen,rank)]
        if not c['n']:continue
        # One-sided 95% Wilson bound limits each rank's allocated mass.
        n=c['n']; rate=c['hit']/n; z=1.645
        lower=(rate+z*z/(2*n)-z*sqrt(rate*(1-rate)/n+z*z/(4*n*n)))/(1+z*z/n)
        if lower>0:result.append([v,min(prob,lower)])
    return result


def offer(table,side,events,turn,move):
    keys=private_keys(side,events,turn,move)
    result=[]
    for h in (1,2):
        choices=[]
        for i in (2,1,0):
            k=json.dumps([h,i,*keys[i]],separators=(',',':'))
            if k in table:
                choices=table[k]; break
        for suffix_,prob in choices:
            middle=decode(keys[1][-1],suffix_[0]);following=decode(middle,suffix_[1])
            rest=['-','-','-']
            if h==2:
                third=decode(following,suffix_[3]);rest=[suffix_[2],third,decode(third,suffix_[4])]
            result.append([prob,middle,following,*rest])
    return result

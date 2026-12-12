"""Calibrate one cap per clock shape to the same spend, then test transfer on fixed histories."""
from collections import defaultdict
from itertools import combinations
import hashlib
import json
from pathlib import Path
from statistics import mean
import sys
import numpy as np

import simulator

WINDOWS={'flat':(0,0),'middle':(11,25),'late':(26,45)}


def trajectory(game, policy, window, efficiency):
    bank=180.;lowest=bank; costs=[]
    for m in game:
        spent=m['total']
        if m['hadSearch']:
            active=window[0]<=m['n']<=window[1]
            cur=policy if not active else (policy[0]*1.45,policy[1]*1.45,*policy[2:])
            available=simulator.budget(cur,m['n'],bank,m['belief'],m['setup'])
            spent+=available*efficiency[m['phase']]-m['refine']
        bank-=spent;lowest=min(lowest,bank);costs.append(spent)
        if bank<0:break
        bank+=2
    return dict(final=bank,low=lowest,flag=lowest<0,cost=costs)


def calibrated_caps(training,efficiency):
    target=mean(trajectory(g,simulator.POLICIES['T2'],(0,0),efficiency)['final'] for g in training)
    caps={}
    for key,window in WINDOWS.items():
        def evaluate(cap):
            return mean(trajectory(g,(cap,cap,0,30,12),window,efficiency)['final'] for g in training)
        lo,hi=1.,16.
        if not evaluate(lo)>=target>=evaluate(hi):raise ValueError(('Unreachable training target',key))
        for _ in range(28):
            mid=(lo+hi)/2
            if evaluate(mid)>target:lo=mid
            else:hi=mid
        cap=(lo+hi)/2
        if abs(evaluate(cap)-target)>.05:raise ValueError('Unmatched training costs')
        caps[key]=cap
    return target,caps


def evaluate(games,caps,efficiency):
    paired=defaultdict(dict)
    for k,ms,failure in games:
        if failure is not None:raise ValueError(('Archived worker failure',k,failure))
        pair=(k[0],k[1],k[2]);color=k[3]
        if color in paired[pair]:raise ValueError(('Duplicate slot',k))
        paired[pair][color]=ms
    stray=sum(len(v) for v in paired.values() if set(v)!={'white','black'})
    groups=[list(v.values()) for v in paired.values() if set(v)=={'white','black'}]
    samples={k:[] for k in caps};flags={k:0 for k in caps};floors={k:180. for k in caps}
    # A missing partner excludes a cost comparison, but cannot erase a time flag.
    for v in paired.values():
        if len(v)==2:continue
        for g in v.values():
            for k,cap in caps.items():
                r=trajectory(g,(cap,cap,0,30,12),WINDOWS[k],efficiency)
                flags[k]+=int(r['flag']);floors[k]=min(floors[k],r['low'])
    for group in groups:
        paired_rows=[]
        for g in group:
            rows={k:trajectory(g,(cap,cap,0,30,12),WINDOWS[k],efficiency) for k,cap in caps.items()}
            for k,r in rows.items():
                flags[k]+=int(r['flag']);floors[k]=min(floors[k],r['low'])
            paired_rows.append(rows)
        if any(r['flag'] for rows in paired_rows for r in rows.values()):continue
        for rows in paired_rows:
            for k,r in rows.items():samples[k].append(r['cost'])
    if not samples['flat']:raise ValueError('No complete comparisons')
    deltas={}
    for k,j in combinations(caps,2):
        differences=[sum(a)-sum(b) for a,b in zip(samples[k],samples[j])]
        splits={}
        for lo,hi in ((1,30),(31,60),(61,10000)):
            ds=[d for d,g in zip(differences,samples[k]) if lo<=len(g)<=hi]
            splits[str(lo)]=dict(games=len(ds),mean=mean(ds) if ds else None)
        deltas[k+' minus '+j]=dict(mean=mean(differences),p90Absolute=float(np.quantile(np.abs(differences),.9)),
                                    byOwnTurns=splits)
    shifts={}
    for k,(lo,hi) in WINDOWS.items():
        if k=='flat':continue
        costs=lambda arm: [x for g in samples[arm] for x in g[lo-1:hi]]
        shifts[k]=mean(costs(k))-mean(costs('flat'))
    matched=all(abs(d['mean'])<=3 and d['p90Absolute']<=10 for d in deltas.values())
    return dict(completeInputPairs=len(groups),unmatchedSeats=stray,gamesForCosts=len(samples['flat']),
                flagCounts=flags,lowestBank=floors,spendDifferences=deltas,secondsShiftedIntoWindow=shifts,
                spendGate=matched and min(shifts.values())>=.4,safetyGate=max(flags.values())==0 and min(floors.values())>=5)


def main(paths):
    model,archive,stress=paths
    efficiency=json.loads(model.read_text())['phasesEfficiency']
    games,excluded=simulator.read([archive]);pressure,bad=simulator.read([stress])
    training=[m for (study,arm,pair,color),m,_ in games if study=='attack-confirm-v10' and arm=='A3' and pair<60]
    if len(training)!=120:raise ValueError('Development sample mismatch')
    target,caps=calibrated_caps(training,efficiency)
    panels={}
    for opponent in ('v10','v9','v8'):
        panel=[row for row in games if row[0][0]=='attack-confirm-'+opponent and
               row[0][1]=='A3' and (opponent!='v10' or row[0][2]>=60)]
        panels[opponent]=evaluate(panel,caps,efficiency)
    stressed=evaluate(pressure,caps,efficiency)
    return dict(calibrationGames=len(training),targetMeanFinalBank=target,capSeconds=caps,validation=panels,
                stress=stressed,excluded={**excluded,**bad},passed=all(v['spendGate'] for v in panels.values()) and stressed['safetyGate'],
                inputs={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in paths})


if __name__=='__main__':
    dest,*inputs=map(Path,sys.argv[1:])
    report=main(inputs)
    with dest.open('x') as out:json.dump(report,out,indent=2,allow_nan=False)

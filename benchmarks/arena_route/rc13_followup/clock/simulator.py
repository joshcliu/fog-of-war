"""Account for recorded 180+2 turns and simulate other clock policies on frozen trajectories."""
from collections import Counter,defaultdict
import gzip
import hashlib
import json
from pathlib import Path
import statistics
import sys
import numpy as np

POLICIES={'stock':(8,8,0,30,20),'T2':(3.5,6,10,30,12),'T3':(3.5,6.5,10,12,12)}


def phase(n):
    return '01-10' if n<=10 else '11-20' if n<=20 else '21-30' if n<=30 else '31-45' if n<=45 else '46-60' if n<=60 else '61+'


def budget(policy,n,bank,belief,construction):
    early,cap,cut,reserve,share=policy
    available=bank-belief
    whole=min(max(1.,min(early if n<=cut else cap,(available-reserve)/share)),max(.01,(available-.5)/2))
    return max(.4*whole,whole-construction)


def read(paths):
    games=[];quarantine={}; seen=set()
    for path in paths:
        with gzip.open(path,'rt') as raw:
            for l in raw:
                g=json.loads(l);key=(g['study'],g['arm'],g['pair'],g['color'])
                if key in seen: raise ValueError(key)
                seen.add(key)
                if g['excluded']:
                    quarantine[str(key)]=g['excluded'];continue
                cost=[]; last_engine=0.; last_count=1
                for n,v in enumerate(g['turns'],1):
                    r=dict(zip(g['columns'],v));search=r['searchSeconds'] or 0;setup=r['constructionSeconds'] or 0
                    belief=r['beliefSeconds'] or 0;engine=r['engineSeconds'];step=0 if engine is None else engine-last_engine
                    if engine is not None:last_engine=engine
                    cost.append(dict(n=n,phase=phase(n),bank=r['bank'],total=r['refereeSeconds'],belief=belief,
                        setup=setup,refine=search-setup,king=r['kingCheckSeconds'] or 0,engineDelta=step,
                        other=r['refereeSeconds']-belief-search-(r['kingCheckSeconds'] or 0),hadSearch=bool(search),
                        before=last_count,after=r['positions'],refereeOffset=r['refereeSeconds']-(r['replySeconds'] or 0)))
                    last_count=r['positions']
                if not cost: raise ValueError(key)
                games.append((key,cost,g['failedSide']))
    return games,quarantine


def stats(values):
    x=np.asarray(values)
    return dict(mean=float(x.mean()),p50=float(np.median(x)),p95=float(np.quantile(x,.95)),p99=float(np.quantile(x,.99)),max=float(x.max()))


def grade(policy,k,moves,efficiency):
    bank=180.; floor=bank; before_increment=bank; trajectory=[]; foreseen=[]
    for m in moves:
        n=m['n']; before=bank
        if m['hadSearch']:
            available=budget(policy,n,bank,m['belief'],m['setup'])
            spent=m['total']-m['refine']+available*efficiency[m['phase']]
        else:spent=m['total']
        before_increment=min(before_increment,bank-spent)
        bank=bank-spent+2;floor=min(floor,bank)
        actual=m['bank']+2-m['total']
        trajectory.append(bank-actual)
        foreseen.append(spent)
        if before<spent:break
    a=moves[-1]['bank']+2-moves[-1]['total']
    return dict(final=bank,actual=a,delta=bank-a,trajectoryMAE=statistics.mean(map(abs,trajectory)),
        minimum=floor,lowestBeforeIncrement=before_increment,timeLoss=before_increment<0,moveSeconds=foreseen)


def main(paths):
    games,bad=read(paths);fit=defaultdict(list)
    for (study,arm,pair,color),moves,_ in games:
        if study=='attack-confirm-v10' and arm=='A3' and pair<60:
            for m in moves:
                if m['hadSearch']:fit[m['phase']].append(m['refine']/budget(POLICIES['stock'],m['n'],m['bank'],m['belief'],m['setup']))
    efficiency={k:statistics.median(v) for k,v in fit.items()}
    rows=[(k,m) for k,ms,_ in games if k[0].startswith('attack-confirm') for m in ms]
    phases={}
    for p in sorted(set(m['phase'] for _,m in rows)):
        selected=[m for _,m in rows if m['phase']==p]
        phases[p]=dict(turns=len(selected),meanSeconds={k:statistics.mean(m[k] for m in selected) for k in
             ('total','belief','setup','refine','king','other','engineDelta')})
    spikes=sorted(((m['belief'],k,m) for k,m in rows), key=lambda x:-x[0])
    limits={}
    for lo,hi in [(0,100),(101,1000),(1001,10000),(10001,99999),(100000,10**9)]:
        subset=[m['belief'] for _,m in rows if m['before'] is not None and lo<=m['before']<=hi]
        if subset:limits[str(lo)+'-'+str(hi)]=dict(turns=len(subset),over1=sum(v>1 for v in subset),**stats(subset))
    cuts=defaultdict(list)
    for k,moves,failure in games:
        if k[0].startswith('attack-confirm'):
            grp=(k[0].split('-')[-1] if k[0]!='attack-confirm-v10' or k[2]>=60 else 'v10-train')
        else:grp=k[0]+'-'+k[1]
        for name,policy in POLICIES.items():
            obs=grade(policy,k,moves,efficiency)
            cuts[grp,name].append(obs)
    summaries={}
    for (group,policy),z in cuts.items():
        deltas=[q['delta'] for q in z]; phase_cost=defaultdict(list)
        for q in z:
            for n,v in enumerate(q['moveSeconds'],1):phase_cost[phase(n)].append(v)
        summaries.setdefault(group,{})[policy]=dict(games=len(z),terminalMedian=statistics.median(q['final'] for q in z),
            actualMedian=statistics.median(q['actual'] for q in z),medianError=statistics.median(deltas),finalMAE=statistics.mean(map(abs,deltas)),
            worstInterimBank=min(q['lowestBeforeIncrement'] for q in z),minFinal=min(q['final'] for q in z),
            trajectoryMAE=statistics.mean(q['trajectoryMAE'] for q in z),timeLosses=sum(q['timeLoss'] for q in z),
            meanSpentByPhase={p:statistics.mean(v) for p,v in phase_cost.items()})
    pass_base=all(abs(summaries[k]['stock']['medianError'])<=3 and summaries[k]['stock']['finalMAE']<8 for k in ('v10','v9','v8'))
    all_turns=[m for _,m in rows]
    report=dict(alignedGames=len(games),quarantine=bad,sourceSha256={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in paths},
        phases=phases,belief=stats([m['belief'] for m in all_turns]),wall=stats([m['total'] for m in all_turns]),
        phasesEfficiency=efficiency,baselineHeldoutPass=pass_base,outputs=summaries,
        turnsWithoutSearch=sum(not m['hadSearch'] for m in all_turns),turns=len(rows),beliefByPreviousTurnPositions=limits,
        spikes=[dict(id=k,turn=m['n'],before=m['before'],after=m['after'],belief=val,referee=m['total'],bank=m['bank']) for val,k,m in spikes[:12]])
    print(json.dumps(report,indent=2))

if __name__=='__main__':main(list(map(Path,sys.argv[1:])))

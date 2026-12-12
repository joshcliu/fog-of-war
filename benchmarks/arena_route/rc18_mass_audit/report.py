"""Reduce per-state mass receipts once every preregistered private case finishes."""
import json
from collections import Counter
from pathlib import Path
from statistics import median
import sys

def ratio(x,y):return x/y if y else 0.
def equal(x,y):return abs(x-y) <= 1.e-7*(1.+max(abs(x),abs(y)))
def med(x):return median(x) if x else None

def position(case):
    target=case['turns'][-1]
    rows=target.get('auditMassByBoard',[])
    if target.get('auditSelected') and not rows:
        raise ValueError(('missing board records',case['id']))
    if len({r[0] for r in rows})!=len(rows):raise ValueError('repeated belief index')
    totals=Counter()
    losses=[];removed=[];rebuilt=0
    for index,mass,old,kept,fresh,stock,first,corrected in rows:
        expected=mass if fresh else mass*kept/old
        if not equal(stock,expected):raise ValueError('measured survival fraction mismatch')
        if not fresh and kept<old:
            losses.append((mass-stock)/mass);removed.append(mass-stock)
        if fresh and old:rebuilt+=1
        totals.update(selected=mass,actual=stock,first=first,fixed_first=corrected)
    for key,metric in [('selected','auditMassSelected'),('actual','auditMassActual'),
                       ('first','auditMassFirst'),('fixed_first','auditMassFixedFirst')]:
        if not equal(totals[key],target.get(metric,0)):raise ValueError((case['id'],key))
    if len(losses)!=target.get('auditMassPartial',0) or not equal(sum(removed),totals['selected']-totals['actual']):
        raise ValueError('raw loss inconsistent with partially surviving pool')
    if rebuilt!=target.get('auditMassFreshReplacement',0):raise ValueError('fresh mismatch')
    for metric in ('auditMassTV','auditPriorTV','auditPriorMax'):
        if not losses and target.get(metric,0)>1.e-8:raise ValueError('prior changed with no partial removal')
    return dict(id=case['id'],seq=case['seq'],eligible=len(rows),partial=len(losses),fullEvictionRebuilt=rebuilt,
                capActive=target.get('droppedOnPath',0)>0,originalDrops=case['originalDropped'],
                raw=totals,rawLost=sum(removed),rawLostShare=ratio(sum(removed),totals['selected']),
                singleAffectedBoardLostFractions=losses,
                firstStockOnly=totals['first'],firstCorrectedOnly=totals['fixed_first'],
                multiOnPathGroups=target.get('auditMassMultiOnPathGroups',0),
                ignoredPositiveNonfirst=target.get('auditMassIgnoredPositiveMembers',0),
                massOnlyTV=target.get('auditMassTV',0),fullPriorTV=target.get('auditPriorTV',0),
                fullPriorMaxGroupChange=target.get('auditPriorMax',0))

def summarize(cases):
    rows=[position(c) for c in cases]
    caps=[r for r in rows if r['capActive']]
    affected=[r for r in rows if r['partial']]
    losses=[v for r in rows for v in r['singleAffectedBoardLostFractions']]
    effect=dict(cases=len(rows),capCases=len(caps),affectedCases=len(affected),
                selected=sum(r['eligible'] for r in rows),partial=len(losses),
                completeEvictionReplaced=sum(r['fullEvictionRebuilt'] for r in rows),
                ignoredPositiveNonfirst=sum(r['ignoredPositiveNonfirst'] for r in rows),
                multiOnPathGroups=sum(r['multiOnPathGroups'] for r in rows),
                medianLostAffectedBoard=med(losses),maxLostAffectedBoard=max(losses,default=0))
    for group,selected in [('all',rows),('cap',caps),('affected',affected)]:
        effect[group]={k:med([r[k] for r in selected]) for k in ('rawLostShare','massOnlyTV','fullPriorTV','fullPriorMaxGroupChange')}
    effect['positions']=rows
    return effect

def main():
    d=Path(sys.argv[1])
    cases=[json.loads(p.read_text()) for p in sorted(d.glob('stock-*.json'))]
    if len(cases)!=24 or not all((d/n).exists() for n in ['complete.json','fixture.json','parity.json']):
        raise ValueError('study incomplete')
    result={s:summarize([c for c in cases if c['stratum']==s]) for s in ('pressure','representative')}
    pp,rp=result['pressure'],result['representative']
    result['eligibleForPureMassExperiment']=pp['affectedCases']>=4 and rp['affectedCases']>=2 and (rp['cap']['fullPriorTV'] or 0)>.01
    print(json.dumps(result,indent=2))
if __name__=='__main__':main()

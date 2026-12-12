"""Score predeclared Linux mask and native-search comparisons by opening seed."""
from collections import defaultdict
import random


def bootstrap(groups, score):
    values=list(groups.values())
    rng=random.Random(341903)
    samples=sorted(score(rng.choices(values,k=len(values))) for _ in range(10000))
    return [samples[249],samples[9749]]


def kernel(log):
    rows=[]
    for line in log.splitlines():
        pair,n,boards,stock,fast,checksum=line.split()
        rows.append(dict(pair=int(pair),parents=int(n),boards=int(boards),stock=float(stock),
                         fast=float(fast),checksum=checksum))
    if {r['pair'] for r in rows}!={-1,*range(36,48)} or len(rows)!=13:
        raise ValueError('Incomplete mask corpus')
    groups={r['pair']:r for r in rows if r['pair']!=-1}
    def gain(rs):
        return 1-sum(r['fast'] for r in rs)/sum(r['stock'] for r in rs)
    saving=gain(groups.values())
    ci=bootstrap(groups,gain)
    return dict(passed=saving>=.15 and ci[0]>0, savings=saving, paired95=ci, timings=rows,
                parentBoards=sum(r['parents'] for r in rows), views=2*sum(r['boards'] for r in rows))


def native(records):
    valid=[]
    issues=[]
    for rec in records:
        if not rec.get('stock'): continue
        a,b=rec['stock'],rec['direct']
        for arm,rows in [('stock',a),('direct',b)]:
            if not rows or len(rows)!=rec['target']: raise ValueError(('Incomplete arm',arm,rec['id']))
        if any(y['empty'] and not x['empty'] for x,y in zip(a,b)) or b[-1]['beliefRepairs']>a[-1]['beliefRepairs']:
            issues.append([rec['id'],'new empty belief or repair'])
        if a[-1]['empty'] or b[-1]['empty']: continue
        for row in (a[-1],b[-1]):
            if row['iterations']<=0 or row['loopSeconds']<=0:
                issues.append([rec['id'],'no active search'])
                break
        else:
            valid.append(rec)
    groups=defaultdict(list)
    for rec in valid: groups[rec['pair']].append(rec)
    def ratio(selection, metric):
        totals=[[0,0.],[0,0.]]
        for group in selection:
            for rec in group:
                for i,arm in enumerate(('stock','direct')):
                    r=rec[arm][-1]
                    totals[i][0]+=r[metric]
                    totals[i][1]+=r['loopSeconds']
        return (totals[1][0]*totals[0][1])/(totals[1][1]*totals[0][0])
    coverage={(r['color'],r['target']) for r in valid}
    if not valid: return dict(passed=False,compared=0,issues=issues)
    gain=ratio(groups.values(),'loopExpansions')-1
    ci=bootstrap(groups,lambda g:ratio(g,'loopExpansions')-1)
    iterations=ratio(groups.values(),'iterations')
    return dict(passed=not issues and len(valid)>=16 and len(coverage)==6 and gain>=.04 and ci[0]>0 and iterations>=.98,
                compared=len(valid),groups=len(groups),coverage=sorted(coverage),gain=gain,paired95=ci,
                iterationRateRatio=iterations,issues=issues)

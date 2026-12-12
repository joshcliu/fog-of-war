"""Compare reply models only after the worker has written every scheduled forecast."""
from collections import defaultdict
import math
import random
from statistics import mean


def loss(dist,observed):
    if any(not math.isfinite(p) or p<0. for p in dist.values()) or abs(sum(dist.values())-1)>2e-5:
        raise ValueError('Invalid sealed distribution')
    p=dist.get(observed,0.)
    return 1.+sum(x*x for x in dist.values())-2*p,-math.log(max(1e-8,p))


def evaluate(cases,results,answers):
    if len(cases)!=60 or {c['id'] for c in cases}!=set(results) or set(results)!=set(answers):
        raise ValueError('Incomplete ledgers')
    pairs=defaultdict(lambda:defaultdict(list));by=defaultdict(list);colors=defaultdict(int)
    changed=0
    for c in cases:
        r=results[c['id']];answer=answers[c['id']];op=c['op']
        if r['id']!=c['id'] or bool(answer)!=bool(c['turns']):raise ValueError('Case mismatch')
        gains=(0.,0.)
        if r['status']=='sealed':
            if not answer or r['action']!=c['turns'][-1]['action'] or r['afterOwn']!=c['afterOwn']:raise ValueError('Misaligned forecast')
            f=r['prediction']
            scores={k:loss(f[k],answer['view' if k.endswith('View') else 'move']) for k in ('stockView','fixedView','stockMove','fixedMove')}
            gains=tuple(scores['stock'+s][0]-scores['fixed'+s][0] for s in ('View','Move'))
            if f['stockView'].keys()!=f['fixedView'].keys() or f['stockMove'].keys()!=f['fixedMove'].keys():raise ValueError('Support mismatch')
            tv=.5*sum(abs(x-f['fixedView'][k]) for k,x in f['stockView'].items())
            changed+=tv>.01;colors[c['color']]+=1
            by[op].append(dict(scores=scores,tv=tv,expanded=f['expandedShare'],mixed=f['mixedDepthShare'],
                               missedView=answer['view'] not in f['stockView'],missedMove=answer['move'] not in f['stockMove']))
        elif r['status'] not in ('short','no covered roots','empty belief'):raise ValueError('Invalid disposition')
        pairs[op][c['pair']].append(gains)
    rng=random.Random(342204)
    report={};blocks={}
    for op,table in pairs.items():
        if len(table)!=10 or any(len(z)!=2 for z in table.values()):raise ValueError('Missing paired color')
        blocks[op]=[(mean(r[0] for r in z),mean(r[1] for r in z)) for z in table.values()]
        rows=by[op]
        report[op]=dict(sealed=len(rows),scheduled=20)
        if rows:report[op].update(scores={k:[mean(r['scores'][k][j] for r in rows) for j in (0,1)] for k in rows[0]['scores']},
                meanViewTV=mean(r['tv'] for r in rows),meanExpandedShare=mean(r['expanded'] for r in rows),
                meanMixedShare=mean(r['mixed'] for r in rows),absentViews=sum(r['missedView'] for r in rows),
                absentMoves=sum(r['missedMove'] for r in rows))
    for key in [*blocks,'pooled']:
        groups=list(blocks.values()) if key=='pooled' else [blocks[key]]
        pooled=sum(groups,[])
        def avg(sample,j):return sum(row[j] for row in sample)/len(sample)
        draws=sorted(avg([r for g in groups for r in rng.choices(g,k=len(g))],0) for _ in range(10000))
        report.setdefault(key,{}).update(viewGain=avg(pooled,0),moveGain=avg(pooled,1),pairedView95=[draws[249],draws[9749]])
    ok=(min(report[o]['sealed'] for o in blocks)>=15 and all(colors[c]>=12 for c in ('white','black')) and changed>=12
        and report['v10']['viewGain']>=.005 and min(report[o]['viewGain'] for o in ('v9','v8'))>=0
        and report['pooled']['pairedView95'][0]>0 and report['pooled']['moveGain']>=0)
    return dict(passed=ok,reports=report,meaningfullyChanged=changed,byColor=dict(colors),scoreOrder=['multiclass Brier','log loss'])

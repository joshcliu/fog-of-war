import json
import math
import random
from collections import defaultdict


def losses(probs, observed):
    p=probs.get(observed,0.)
    best=max(probs.values())
    tied=[k for k,v in probs.items() if abs(v-best)<1e-12]
    return (1.+sum(x*x for x in probs.values())-2*p,-math.log(max(1e-8,p)),float(observed in tied)/len(tied))


def blend(native, other):
    return {m:(2*native.get(m,0.)+other.get(m,0.))/3. for m in native.keys()|other.keys()}


def grade(cases, rows, answers):
    ids={c['id'] for c in cases}
    if set(rows)!=ids or set(answers)!=ids:raise ValueError('Missing case or answer')
    groups=defaultdict(list)
    for c in cases:
        r=rows[c['id']]; answer=answers[c['id']]
        if (answer is None)!=(not c['turns']):raise ValueError('Signal alignment mismatch')
        data=None
        if r['status']=='sealed':
            if r['conditionedOn']!=c['turns'][-1]['move'] or r['turns']!=c['turn']:
                raise ValueError('Forecast for wrong own move')
            q=r['forecast']
            modes={k:q[k] for k in ('native','uniform','table','reach') if k in q}
            modes.update(challenger=blend(q['native'],q['table']),smoothing=blend(q['native'],q['uniform']))
            data={k:losses(v,answer) for k,v in modes.items()}
            data['legalSupport']=q['legal'].get(answer,0.)
        groups[c['opponent']].append((c['pair'],data))
    out={};pairsets={}
    for opp,z in groups.items():
        valid=[v for _,v in z if v is not None]
        names=('native','uniform','table','reach','challenger','smoothing')
        out[opp]=dict(scheduled=len(z),answered=len(valid),
                     scores={k:[sum(v[k][i] for v in valid if k in v)/sum(k in v for v in valid) for i in range(3)]
                             for k in names if any(k in v for v in valid)},
                     zeroLegalSupport=sum(v['legalSupport']==0 for v in valid))
        pairs=defaultdict(list)
        for pair,d in z:
            pairs[pair].append([d[k][0]-d['challenger'][0] for k in ('native','smoothing')] if d else [0.,0.])
        if any(len(v)!=2 for v in pairs.values()):raise ValueError('Unpaired colors')
        pairsets[opp]=[[sum(row[j] for row in v)/2 for j in (0,1)] for v in pairs.values()]
    rng=random.Random(313708)
    for key in [*groups,'pooled']:
        blocks=list(pairsets.values()) if key=='pooled' else [pairsets[key]]
        rows=[row for b in blocks for row in b]
        gain=[sum(r[j] for r in rows)/len(rows) for j in (0,1)]; draws=[[],[]]
        for _ in range(5000):
            sample=[row for block in blocks for row in rng.choices(block,k=len(block))]
            for j in (0,1):draws[j].append(sum(r[j] for r in sample)/len(sample))
        out.setdefault(key,{}).update(gainVsNative=gain[0],gainVsSmoothing=gain[1],
            paired95={k:[sorted(v)[124],sorted(v)[4874]] for k,v in zip(('vsNative','vsSmoothing'),draws)})
    pooled=out['pooled']
    ok=(sum(out[k]['answered'] for k in groups)>=40 and all(out[k]['answered']>=10 and out[k]['gainVsSmoothing']>=0 for k in groups)
        and pooled['gainVsNative']>0 and pooled['paired95']['vsSmoothing'][0]>0)
    return dict(arms=out,advance=ok,scoreOrder=['Brier','logLoss','topOne'])

"""Compare eligible defender variants with both matched controls against v7."""
import random
import statistics
from unittest.mock import patch
from benchmarks.v7_defender_memory import study as worker
from benchmarks.v7_defender_memory.study import ARMS, field


def summarize(p,specs,rows):
    expected={s['id']:s for s in specs}
    assert len(expected)==len(rows)==len({r['id'] for r in rows})
    assert all(all(r[k]==v for k,v in expected[r['id']].items()) for r in rows)
    seeds=sorted({r['seed'] for r in rows})
    arms=sorted({r['arm'] for r in rows})
    opponents=p['opponents']
    cells={(r['arm'],r['opponent'],r['seed'],r['color']):r['points'] for r in rows}
    def block(a,op,s):
        return statistics.mean(cells[a,o,s,c] for o in op for c in field.SIDES)
    def effects(items):
        rng=random.Random(p['bootstrapSeed'])
        boot=sorted(sum(rng.choices(items,k=len(items)))/len(items) for _ in range(20000))
        return dict(mean=statistics.mean(items),interval95=[boot[499],boot[19499]])
    scores={}
    for a in arms:
        group=[r for r in rows if r['arm']==a]
        score={}
        for name,op in [('field',opponents)]+[(o,[o]) for o in opponents]:
            vals=[block(a,op,s) for s in seeds]
            selected=[r for r in group if r['opponent'] in op]
            score[name]=dict(games=len(selected),points=sum(r['points'] for r in selected),**effects(vals),
                             vsOrdinary=effects([v-block('ordinary',op,s) for v,s in zip(vals,seeds)]),
                             vsSubmitted=effects([v-block('v7',op,s) for v,s in zip(vals,seeds)]))
        scores[a]=score
    forfeits=[dict(game=r['id'],side=r['forfeit'],candidateFailure=r['forfeit']==r['color'],
                   reason=r['reason']) for r in rows if r['forfeit']]
    gains={}
    if all(a in arms for a in ARMS):
        for name,coeff in [('memory',[-.5,.5,-.5,.5]),('depth',[-.5,-.5,.5,.5]),('interaction',[1,-1,-1,1])]:
            gains[name]=effects([sum(c*block(a,opponents,s) for a,c in zip(ARMS,coeff)) for s in seeds])
    eligible=[]
    for a in arms:
        if a in ('v7','ordinary'):
            continue
        s=scores[a]
        if (all(s['field'][k]['interval95'][0]>0 for k in ('vsOrdinary','vsSubmitted'))
            and all(s[o]['vsSubmitted']['mean']>0 for o in opponents)
            and not any(r['arm']==a and r['forfeit']==r['color'] for r in rows)):
            eligible.append(a)
    return dict(games=len(rows),scores=scores,fieldFactorial=gains,forfeits=forfeits,
                candidatesForIndependentConfirmation=eligible)


def run(plan, path):
    if plan['opponents'] != ['v7']:
        raise ValueError('Expected submitted v7 as the only opponent')
    with patch.multiple(worker.grid, build=worker.qualifier, roster=worker.roster,
                        summarize=summarize, __file__=worker.__file__):
        try:
            worker.grid.run(plan, path)
        except worker.DiagnosticStop:
            return

"""Matched field for the defender history and reply-depth factorial."""
from collections import Counter
import gzip
import json
from pathlib import Path
import random
import statistics
import sys
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.v7_sighting_games.study import field, grid
from benchmarks.v7_defender_memory.build import build
from benchmarks.v7_defender_memory.probe import ARMS, flags, probe


def qualifier(plan,out):
    receipt=build(plan,out)
    report=probe(out,plan,ROOT/plan['stockfish'],ROOT/plan['modelPython'])
    field.save(out/'private-diagnostics.json',report)
    if not (report['memoryPassed'] or report['depthPassed']):
        field.save(out/'result.json',dict(status='stopped at private diagnostic',games=0))
        raise DiagnosticStop()
    return receipt


class DiagnosticStop(Exception):
    pass


def roster(plan):
    q=field.read(ROOT/plan['output']/'private-diagnostics.json')
    modes=['ordinary','v7']
    if q['memoryPassed']:
        modes.append('memory')
    if q['depthPassed']:
        modes.append('depth')
    if q['memoryPassed'] and q['depthPassed']:
        modes.append('both')
    return [dict(s,arm=a,id=s['id'].replace('challenger',a))
            for s in field.fixture(plan,'match') if s['arm']=='challenger' for a in modes]


def command(p,s,side,out,dest):
    if side!=s['color'] or s['arm']=='v7':
        return grid.original_command(p,s,side,out,dest)
    args=field.jobs.actor(p,dest/(side+'.jsonl'),s[side+'Seed'],out/'brain')
    args[1:1]=[k+'='+v for k,v in flags(s['arm']).items()]
    return args+['--laboratory']


def game(p,dest):
    grid.ready(p,dest)
    with patch.object(field,'command',command):
        field.play(p,dest)
    row=field.read(dest/'audited.json')
    log=dest/(row['color']+'.jsonl.gz')
    usage=Counter()
    if log.exists():
        with gzip.open(log,'rt') as f:
            for t in map(json.loads,f):
                if t['decisionSource']!='search':
                    continue
                a=row['arm']
                assert t['tacticalEnabled']
                assert ('sightCalls' in t)==(a!='v7')
                if a!='v7':
                    assert t['combinedBelief'] and 'memoryReplyChanges' not in t
                    assert t['defenderMemory']==(a in ('both','memory'))
                    assert t['defenderDepth']==(a in ('both','depth'))
                    assert 0<=t['newReplyPairs']<=t['completeReplyPairs']
                for k in ('searchSeconds','iterations','sightCalls','memoryExtensions','multipleMemories',
                          'memorySeconds','memoryTimedOut','newReplyPairs','completeReplyPairs','alternativeReplyPairs'):
                    usage[k]+=t.get(k,0)
                usage['searchTurns']+=1
    else:
        assert row['forfeit']
    row['usage']=dict(usage)
    field.save(dest/'audited.json',row)
    if row['forfeit'] and (not row['plies'] or 'startup' in row['reason'].lower()):
        field.save(ROOT/p['output']/'startup-failures'/(row['id']+'.json'),row)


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
            and all(s[o]['vsSubmitted']['mean']>0 for o in ('v7','greedy'))
            and not any(r['arm']==a and r['forfeit']==r['color'] for r in rows)):
            eligible.append(a)
    return dict(games=len(rows),scores=scores,fieldFactorial=gains,forfeits=forfeits,
                candidatesForIndependentConfirmation=eligible)


if __name__=='__main__':
    path=Path(sys.argv[1]).resolve()
    p=field.read(path)
    limited=field.bank.shared.limited_bot
    with patch.object(field.bank.shared,'limited_bot',lambda parent,d,n,log:limited(parent,d,1,log)):
        if len(sys.argv)==2:
            with field.bank.compute_slot(p['id']),patch.multiple(grid,build=qualifier,roster=roster,
                                                                 summarize=summarize,__file__=__file__):
                try:
                    grid.run(p,path)
                except DiagnosticStop:
                    print('Neither private-history gate passed. Zero games.',flush=True)
        elif sys.argv[2]=='--lane':
            with patch.object(field.prior.isolated_bank_study,'ObservedStops',field.prior.PatientStops):
                lane=Path(sys.argv[3])
                field.prior.isolated_bank_study.lane_contract(lane)
                for i in range(2):
                    dest=lane/('uci-'+str(i))
                    dest.mkdir()
                    grid.ready(p,dest)
        else:
            if len(list((ROOT/p['output']/'startup-failures').iterdir()))>=p['startupFailureHold']:
                raise RuntimeError('Repeated startup forfeits. Hold for review.')
            game(p,Path(sys.argv[2]))

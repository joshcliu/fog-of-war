"""Run three matched opening-root schedules against frozen submitted v7."""
from collections import Counter
import gzip
import json
from pathlib import Path
import random
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.v8_opening_census.study import field, grid, parent
from benchmarks.v8_nine_turn_decay.build import build
from benchmarks.v8_nine_turn_decay.probe import MODES, flags, preflight, verify


def roster(plan):
    rows=[]
    for s in field.fixture(plan,'match'):
        if s['arm']!='challenger':
            continue
        flip=((s['seed']-plan['firstSeed'])//2)%2
        for mode in MODES:
            rows.append(dict(s,mode=mode,id=s['id'].replace('challenger',mode),
                             whiteSeed=s['seed']+100000*flip,blackSeed=s['seed']+100000*(1-flip)))
    return rows


def command(plan,spec,side,out,dest):
    if side!=spec['color']:
        return grid.original_command(plan,spec,side,out,dest)
    args=field.jobs.actor(plan,dest/(side+'.jsonl'),spec[side+'Seed'],out/'brain')
    args[1:1]=[f'{key}={value}' for key,value in flags(spec['mode']).items()]
    return [*args,'--laboratory']


def audit(plan,dest):
    grid.ready(plan,dest)
    with patch.object(field,'command',command):
        field.play(plan,dest)
    row=field.read(dest/'audited.json')
    side=row['color']
    seat=field.SIDES.index(side)
    with gzip.open(dest/'replay.json.gz','rt') as stream:
        frames=json.load(stream)['frames']
    path=dest/(side+'.jsonl.gz')
    turns={}
    if path.exists():
        with gzip.open(path,'rt') as stream:
            turns={r['decision']:r for r in map(json.loads,stream)}
    else:
        assert row['forfeit']
    buckets={k:Counter() for k in ('1-9','10-29','30+')}
    for ply in range(1+seat,len(frames),2):
        n=(ply+1)//2
        if ply<=len(row['opening']):
            continue
        t=turns.get(n,{})
        counts=buckets['1-9' if n<=9 else '10-29' if n<30 else '30+']
        counts['turns']+=1
        if t:
            assert t['move']==frames[ply]['move']
        counts['chargedSeconds']+=frames[ply-1]['clocks'][seat]+plan['clock'][1]-frames[ply]['clocks'][seat]
        if ply+2<len(frames):
            ret=turns.get(n+1,{})
            deep=ret.get('priorDeepReplyMoves','').split()
            counts['returns']+=1
            counts['actualReplyDeep']+=int(t.get('decisionSource')=='search' and ret.get('decisionSource')=='search' and frames[ply+1]['move'] in deep)
        if t.get('decisionSource')!='search':
            counts['fallbackOrMissing']+=1
            continue
        verify(t,row['mode'],n)
        counts.update(searches=1, iterations=t['iterations'], covered=t['censusCovered'], available=t['positions'],
                      target=t['rootTarget'], fresh=t['freshWorlds'], carriedInBelief=t['scheduleCoveredBefore'],
                      aboveTarget=int(t['scheduleCoveredBefore']>t['rootTarget']), memoryStops=int(t['censusMemoryStop']),
                      completedAll=int(t['censusComplete']), eligibleGradual=int(n in range(10,30) and t['rootTarget']>64 and t['freshWorlds']>0))
    row['openingAudit']={k:dict(v) for k,v in buckets.items()}
    field.save(dest/'audited.json',row)
    if row['forfeit'] and (row['plies']==0 or 'startup' in row['reason'].lower()):
        field.save(ROOT/plan['output']/'startup-failures'/(row['id']+'.json'),row)


def summarize(plan,specs,rows):
    expected={r['id']:r for r in specs}
    cells={(r['seed'],r['color'],r['mode']):r for r in rows}
    assert len(expected)==len(cells)==len(rows)==600
    assert all(all(r[k]==v for k,v in expected[r['id']].items()) for r in rows)
    seeds=sorted({r['seed'] for r in rows})
    groups=[[s for s in seeds if bool(cells[s,'white','gradual64']['opening'])==prefix] for prefix in (False,True)]
    assert list(map(len,groups))==[50,50]
    for seed in seeds:
        ref=cells[seed,'white','gradual64']
        for side in field.SIDES:
            for mode in MODES:
                r=cells[seed,side,mode]
                assert all(r[k]==ref[k] for k in ('opening','whiteSeed','blackSeed','opponent'))
    def interval(by_seed):
        rng=random.Random(plan['bootstrapSeed'])
        values=[[by_seed[s] for s in group] for group in groups]
        draws=sorted(sum(sum(rng.choices(v,k=50)) for v in values)/100 for _ in range(20000))
        return [draws[499],draws[19499]]
    scores={}; blocks={}
    for mode in MODES:
        group=[r for r in rows if r['mode']==mode]
        blocks[mode]={s:sum(cells[s,c,mode]['points'] for c in field.SIDES)/2 for s in seeds}
        totals={}
        for phase in ('1-9','10-29','30+'):
            counts=Counter()
            for r in group:counts.update(r['openingAudit'][phase])
            totals[phase]=dict(counts)
        scores[mode]=dict(points=sum(r['points'] for r in group),games=len(group),score95=interval(blocks[mode]),
            colors={c:sum(r['points'] for r in group if r['color']==c) for c in field.SIDES},
            forfeits=[r['id'] for r in group if r['forfeit']],phases=totals)
    contrasts={}
    for ctrl in ('step64','step256'):
        delta={s:blocks['gradual64'][s]-blocks[ctrl][s] for s in seeds}
        contrasts[ctrl]=dict(gain=sum(delta.values())/100,paired95=interval(delta))
    a=scores['gradual64']
    eligible=(a['points']>=120 and a['score95'][0]>.5 and contrasts['step64']['paired95'][0]>0
              and contrasts['step256']['gain']>=0 and all(not r['forfeits'] for r in scores.values())
              and a['phases']['10-29'].get('eligibleGradual',0)>0)
    return dict(arms=scores,gradualMinusControl=contrasts,eligibleForFreshReplication=eligible)


def execute(plan, path, stage, specs, lanes):
    out = ROOT / plan['output']
    pilot = dict(plan, openings=[[]], firstSeed=plan['safetySeed'])
    fixtures = [dict(s, stage='safety') for s in roster(pilot)]
    rows = parent.execute(plan, path, 'safety', fixtures, lanes)
    failures = [r['id'] for r in rows if r['forfeit']]
    startup = grid.audit_starts(sorted((out/'safety').glob('*/startup.jsonl')), 1)
    field.save(out/'safety-summary.json', dict(games=len(rows), forfeits=failures, startup=startup))
    if len(rows) != 6 or failures:
        raise RuntimeError('Nine-turn schedule safety gate failed')
    return parent.execute(plan, path, stage, specs, lanes)


def main():
    path=Path(sys.argv[1]).resolve()
    plan=field.read(path)
    out=ROOT/plan['output']
    limited=field.bank.shared.limited_bot
    with patch.object(field.bank.shared,'limited_bot',lambda cls,d,n,log:limited(cls,d,1,log)):
        if len(sys.argv)==2:
            with (field.bank.compute_slot(plan['id']),patch.object(parent,'__file__',__file__),
                  patch.multiple(field.jobs,execute=execute,probe=preflight),
                  patch.multiple(grid,build=build,roster=roster,summarize=summarize,__file__=__file__)):
                grid.run(plan,path)
        elif sys.argv[2]=='--lane':
            with patch.object(field.prior.isolated_bank_study,'ObservedStops',field.prior.PatientStops):
                field.prior.isolated_bank_study.lane_contract(Path(sys.argv[3]))
        else:
            if len(list((out/'startup-failures').iterdir()))>=plan['startupFailureHold']:
                raise RuntimeError('Repeated startup failures')
            audit(plan,Path(sys.argv[2]))


if __name__=='__main__':
    main()

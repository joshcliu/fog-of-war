"""Play both treatments on disjoint pinned lanes against the submitted v7 worker."""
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
from benchmarks.v7_fresh_grid import study as grid
from benchmarks.v7_sighting_games.build import build
field=grid.field


def roster(plan):
    games=[]
    for spec in field.fixture(plan,'match'):
        if spec['arm']!='challenger':
            continue
        modes=['score']
        if spec['seed']-plan['firstSeed']<50:
            modes.append('filter')
        for mode in modes:
            games.append(dict(spec,mode=mode,id=spec['id'].replace('challenger',mode)))
    assert Counter(x['mode'] for x in games)=={'score':200,'filter':100}
    return games


def command(plan,spec,side,out,dest):
    if side!=spec['color']:
        return grid.original_command(plan,spec,side,out,dest)
    args=field.jobs.actor(plan,dest/(side+'.jsonl'),spec[side+'Seed'],out/'brain')
    args.insert(1,'FOGITOS_EXACT_BELIEF=1')
    if spec['mode']=='score':
        args.insert(1,'FOGITOS_PRICE_SIGHTING=1')
    return [*args,'--laboratory']


def game(plan,dest):
    grid.ready(plan,dest)
    with patch.object(field,'command',command):
        field.play(plan,dest)
    r=field.read(dest/'audited.json')
    usage=Counter()
    for side in field.SIDES:
        log=dest/(side+'.jsonl.gz')
        if not log.exists():
            assert r['forfeit']
            continue
        with gzip.open(log,'rt') as f:
            for t in map(json.loads,f):
                if side!=r['color']:
                    assert 'sightCalls' not in t and 'revealRejectedTotal' not in t
                    continue
                if 'beliefSeconds' in t:
                    assert t['combinedBelief']
                    usage['peakCumulativeSkips']=max(usage['peakCumulativeSkips'],t['revealRejectedTotal'])
                if t['decisionSource']!='search':
                    continue
                usage['searches']+=1
                usage['iterations']+=t['iterations']
                usage['samplerTimeouts']+=int(t['samplerExpired'])
                assert t['tacticalEnabled']
                assert ('sightCalls' in t)==(r['mode']=='score')
                if r['mode']=='score':
                    assert 0<=t['sightPairs']<=12 and 0<=t['sightMass']<=1.000001
                    assert t['sightDirected']==0 or t['sightSignals']==1
                    for k in ('sightCalls','sightPairs','sightMass','sightProbes','sightDirected','sightSignals','sightSeconds'):
                        usage[k]+=t[k]
    r['usage']=dict(usage)
    field.save(dest/'audited.json',r)
    if r['forfeit'] and (r['plies']==0 or 'startup' in r['reason'].lower()):
        field.save(ROOT/plan['output']/'startup-failures'/(r['id']+'.json'),r)


def summarize(plan,specs,rows):
    expected={s['id']:s for s in specs}
    assert len(rows)==len(expected)==len({r['id'] for r in rows})==300
    assert all(all(r[k]==v for k,v in expected[r['id']].items()) for r in rows)
    def interval(values):
        rng=random.Random(plan['bootstrapSeed'])
        boot=sorted(sum(rng.choices(values,k=len(values)))/len(values) for _ in range(20000))
        return [boot[499],boot[19499]]
    blocks={}
    arms={}
    for name,n in [('filter',100),('score',200)]:
        group=[r for r in rows if r['mode']==name]
        cells={(r['seed'],r['color']):r['points'] for r in group}
        assert len(cells)==len(group)==n
        seeds=sorted({s for s,_ in cells})
        assert len(seeds)==n//2
        vals=blocks[name]={s:statistics.mean(cells[s,c] for c in field.SIDES) for s in seeds}
        usage=Counter()
        for r in group:
            usage.update(r['usage'])
        arms[name]=dict(points=sum(cells.values()),games=n,score95=interval(list(vals.values())),
                        wdl=[sum(v==p for v in cells.values()) for p in (1,.5,0)],
                        byColor={c:sum(cells[s,c] for s in seeds) for c in field.SIDES},usage=dict(usage),
                        forfeits=[{'id':r['id'],'side':r['forfeit'],'reason':r['reason']} for r in group if r['forfeit']])
    delta=[blocks['score'][s]-v for s,v in blocks['filter'].items()]
    paired=interval(delta)
    supported=arms['score']['usage'].get('sightDirected',0)>0
    return dict(arms=arms,pairedGames=100,scoreMinusFilter=statistics.mean(delta),paired95=paired,
                candidateForFieldTest=supported and not any(a['forfeits'] for a in arms.values())
                and arms['score']['score95'][0]>.5 and paired[0]>0)


if __name__=='__main__':
    path=Path(sys.argv[1]).resolve()
    plan=field.read(path)
    limited=field.bank.shared.limited_bot
    with patch.object(field.bank.shared,'limited_bot',lambda parent,d,n,log:limited(parent,d,1,log)):
        if len(sys.argv)==2:
            with field.bank.compute_slot(plan['id']),patch.multiple(grid,build=build,roster=roster,
                                                                  summarize=summarize,__file__=__file__):
                grid.run(plan,path)
        elif sys.argv[2]=='--lane':
            with patch.object(field.prior.isolated_bank_study,'ObservedStops',field.prior.PatientStops):
                field.prior.isolated_bank_study.lane_contract(Path(sys.argv[3]))
        else:
            if len(list((ROOT/plan['output']/'startup-failures').iterdir()))>=plan['startupFailureHold']:
                raise RuntimeError('Repeated startup forfeits; hold new admissions')
            game(plan,Path(sys.argv[2]))

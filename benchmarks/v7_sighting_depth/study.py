"""Equal-clock, color-paired test of matched-depth versus mixed-depth sighting estimates."""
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
from benchmarks.v7_sighting_depth.build import FLAG, PARENT, build
from benchmarks.v7_sighting_depth.probe import probe

MATCHES=(('matched','legacy'), ('matched','v7'), ('legacy','v7'))


def roster(p):
    rows=[]
    for s in field.fixture(p,'match'):
        if s['arm']!='challenger':
            continue
        for arm,opp in MATCHES:
            rows.append(dict(s,arm=arm,opponent=opp,id=f"{arm}-{opp}-{s['seed']}-{s['color']}"))
    return rows


def command(p,s,side,out,dest):
    name=s['arm'] if side==s['color'] else s['opponent']
    brain={'matched':out/'brain','legacy':PARENT/'brain','v7':ROOT/p['frozenExperiment']/'brain'}[name]
    args=field.jobs.actor(p,dest/(side+'.jsonl'),s[side+'Seed'],brain)
    if name!='v7':
        args[1:1]=['FOGITOS_EXACT_BELIEF=1','FOGITOS_PRICE_SIGHTING=1']
    if name=='matched':
        args.insert(1,FLAG+'=1')
    return args+['--laboratory']


def checked_build(p,out):
    receipt=build(p,out)
    diagnostic=probe(out,p['diagnosticCases'],ROOT/p['stockfish'],ROOT/p['modelPython'],ROOT/p['frozenExperiment']/'model')
    if not diagnostic['affectedDecisions']:
        raise RuntimeError('No mixed-depth replies in private diagnostics. Stop before games.')
    return receipt


def game(p,dest):
    grid.ready(p,dest)
    with patch.object(field,'command',command):
        field.play(p,dest)
    r=field.read(dest/'audited.json')
    usage={}
    for side in field.SIDES:
        name=r['arm'] if side==r['color'] else r['opponent']
        trace=dest/(side+'.jsonl.gz')
        tally=Counter()
        if trace.exists():
            with gzip.open(trace,'rt') as stream:
                for t in map(json.loads,stream):
                    if t['decisionSource']!='search':
                        continue
                    assert t['tacticalEnabled']
                    assert ('sightCalls' in t)==(name!='v7')
                    assert ('sightValuesRead' in t)==(name=='matched')
                    assert 'sightScoreChanged' not in t  # The shadow scorer runs in diagnostics only.
                    if name=='matched':
                        assert 0<=t['sightValuesChanged']<=t['sightValuesRead']
                    for k in ('iterations','searchSeconds','sightValuesRead','sightValuesChanged','sightDirected','sightSignals'):
                        tally[k]+=t.get(k,0)
                    tally['searches']+=1
        else:
            assert r['forfeit']
        usage[name]=dict(tally)
    r['usage']=usage
    field.save(dest/'audited.json',r)
    if r['forfeit'] and (not r['plies'] or 'startup' in r['reason'].lower()):
        field.save(ROOT/p['output']/'startup-failures'/(r['id']+'.json'),r)


def summarize(p,specs,rows):
    expected={s['id']:s for s in specs}
    assert len(rows)==len(expected)==len({r['id'] for r in rows})==len(p['openings'])*6
    assert all(all(r[k]==v for k,v in expected[r['id']].items()) for r in rows)
    def interval(values):
        rng=random.Random(p['bootstrapSeed'])
        boot=sorted(sum(rng.choices(values,k=len(values)))/len(values) for _ in range(20000))
        return [boot[499],boot[19499]]
    result={}
    blocks={}
    for arm,opp in MATCHES:
        group=[r for r in rows if (r['arm'],r['opponent'])==(arm,opp)]
        cells={(r['seed'],r['color']):r['points'] for r in group}
        seeds=range(p['firstSeed'],p['firstSeed']+len(p['openings']))
        vals=blocks[arm,opp]=[statistics.mean(cells[s,color] for color in field.SIDES) for s in seeds]
        counts=Counter(r['points'] for r in group)
        result[arm+'-'+opp]=dict(points=sum(cells.values()),wdl=[counts[x] for x in (1,.5,0)],
            score95=interval(vals),forfeits=[r['id'] for r in group if r['forfeit']],
            byColor={c:sum(cells[s,c] for s in seeds) for c in field.SIDES})
    delta=[a-b for a,b in zip(blocks['matched','v7'],blocks['legacy','v7'])]
    paired=interval(delta)
    return dict(matchups=result,pairedGainVsV7=statistics.mean(delta),paired95=paired,
        nominateForField=result['matched-legacy']['score95'][0]>.5 and paired[0]>0
        and result['matched-v7']['points']>len(p['openings']) and not any(r['forfeit'] for r in rows))


if __name__=='__main__':
    path=Path(sys.argv[1]).resolve()
    p=field.read(path)
    limited=field.bank.shared.limited_bot
    with patch.object(field.bank.shared,'limited_bot',lambda parent,d,n,log:limited(parent,d,1,log)):
        if len(sys.argv)==2:
            with field.bank.compute_slot(p['id']),patch.multiple(grid,build=checked_build,roster=roster,summarize=summarize,__file__=__file__):
                grid.run(p,path)
        elif sys.argv[2]=='--lane':
            with patch.object(field.prior.isolated_bank_study,'ObservedStops',field.prior.PatientStops):
                field.prior.isolated_bank_study.lane_contract(Path(sys.argv[3]))
        else:
            if len(list((ROOT/p['output']/'startup-failures').iterdir()))>=p['startupFailureHold']:
                raise RuntimeError('Repeated startup failures. Hold admissions.')
            game(p,Path(sys.argv[2]))

"""Matched Black and White tests of the frozen RC3 worker."""
from collections import Counter
import gzip
import json
import random
import statistics
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.v8_sighting_both_seats import package
from benchmarks.v8_sighting_refinement import study as previous

base,field,grid=previous.base,previous.field,previous.grid


def setup(plan,out):
    scratch=base.paths(plan)
    scratch.mkdir(parents=True,exist_ok=False)
    v7=scratch/base.v7.NAME
    assert base.v7.build(v7)==plan['release']
    archives={'v7':v7}
    for arm, name in package.NAMES.items():
        assert package.build(arm,out)==plan['packages'][arm]
        archives['combined' if arm=='candidate' else 'rc2']=out/name
    for mode,path in archives.items():
        dest=scratch/mode
        with ZipFile(path) as archive:
            archive.extractall(dest)
        subprocess.run(['bash',dest/'build.sh'],cwd=scratch,check=True,stdout=subprocess.DEVNULL)
    candidate=scratch/'combined'
    parent=scratch/'rc2'
    assert grid.engine.digest(candidate/'bin/brain-white')==grid.engine.digest(parent/'bin/brain-white')==package.WORKER_SHA
    packed=base.scorer_env(candidate,ROOT/plan['modelPython'])
    source=base.scorer_env(ROOT,ROOT/plan['modelPython'])
    source['FOW_PRIOR_MODEL']=str(ROOT/plan['frozenExperiment']/'model')
    checks={}
    for side in field.SIDES:
        assert base.check_scores('package',packed,side,scratch)==base.check_scores('source',source,side,scratch)
        # Fixed rounds disable the extra pass. This compares the actual router and seat
        # against the previously measured sighting worker, explicitly activated.
        reference=(previous.rc2.package.WHITE/'brain',ROOT/plan['stockfish'],
                   dict(source,FOGITOS_PRICE_SIGHTING='1',FOGITOS_EXACT_BELIEF='1'))
        checks[side]={}
        for arm,d in [('candidate',candidate),('parent',parent)]:
            checks[side][arm]=base.check_native(side,[reference,(d/'bin/brain',d/'bin/stockfish14',packed)])
    field.save(out/'archive-checks.json',dict(packages=plan['packages'],parent=package.SOURCE_SHA,
               native=package.WORKER_SHA,v7=plan['release'],fixedWork=checks))


def game(plan,dest):
    grid.ready(plan,dest)
    with patch.object(field,'command',previous.command):
        field.play(plan,dest)
    row=field.read(dest/'audited.json')
    work=Counter()
    for side in field.SIDES:
        focal=side==row['color']
        arm=row['arm'] if focal else 'v7'
        file=dest/(side+'.jsonl.gz')
        if not file.exists():
            assert row['forfeit']
            continue
        with gzip.open(file,'rt') as stream:
            for turn in map(json.loads,stream):
                if 'beliefSeconds' in turn:
                    assert bool(turn.get('combinedBelief'))==(arm!='v7')
                if turn['decisionSource']!='search':continue
                assert turn['tacticalEnabled'] and ('sightCalls' in turn)==(arm!='v7')
                assert ('refineBudget' in turn)==(arm=='candidate')
                if not focal:continue
                work['searches']+=1
                work['directedTurns']+=turn.get('sightDirected',0)>0
                for key in ('beliefSeconds','searchSeconds','iterations','sightDirected'):
                    work[key]+=turn.get(key,0)
                if arm=='candidate':
                    budget,passes=turn['refineBudget'],turn['refinePasses']
                    assert 0<=budget<=.25 and (not budget or turn['sightDirected']>0)
                    assert not passes or budget>0
                    assert bool(turn['refineChanged'])==(turn['choice']!=turn['beforeRefinement'])
                    assert not turn['refineChanged'] or passes>0
                    work['refinedTurns']+=passes>0
                    work['changedMoves']+=turn['refineChanged']
                    work['refineSeconds']+=turn['refineSeconds']
                    work['refinePasses']+=passes
    row['work']=dict(work)
    field.save(dest/'audited.json',row)
    if row['forfeit'] and (row['plies']==0 or 'startup' in row['reason'].lower()):
        field.save(ROOT/plan['output']/'startup-failures'/(row['id']+'.json'),row)


def summarize(plan,stage,rows):
    scores,_=base.scores(plan,rows)
    clean=all(not r['forfeit'] for r in rows)
    byseat={}
    for arm in {r['arm'] for r in rows}:
        byseat[arm]={}
        for side in field.SIDES:
            group=[r for r in rows if r['arm']==arm and r['color']==side]
            work=Counter()
            for r in group: work.update(r['work'])
            byseat[arm][side]=dict(work=dict(work), starts={
                label:[sum(r['points'] for r in group if bool(r['opening'])==prescribed),
                       sum(bool(r['opening'])==prescribed for r in group)]
                for label,prescribed in [('natural',False),('prescribed',True)]})
    report=dict(scores=scores,bySeat=byseat)
    if stage=='smoke':
        return dict(report,passed=clean and all(byseat['candidate'][s]['work'].get('refinedTurns',0)>0 for s in field.SIDES))
    rng=random.Random(plan['bootstrapSeed'])
    values={(r['seed'],r['arm'],r['color']):r['points'] for r in rows}
    seeds=sorted({r['seed'] for r in rows})
    assert len(seeds)==100 and len(rows)==len(values)==600
    def estimate(xs):
        return dict(change=statistics.mean(xs),paired95=base.ci(xs,rng))
    contrasts={}
    for baseline in ('parent','v7'):
        deltas={side:[values[s,'candidate',side]-values[s,baseline,side] for s in seeds] for side in field.SIDES}
        contrasts[baseline]={side:estimate(ds) for side,ds in deltas.items()}
        contrasts[baseline]['whiteMinusBlack']=estimate([w-b for w,b in zip(deltas['white'],deltas['black'])])
        contrasts[baseline]['both']=estimate([(w+b)/2 for w,b in zip(deltas['white'],deltas['black'])])
    report['matchedChanges']=contrasts
    cand=scores['candidate-v7']
    report['passed']=(clean and cand['points']>=120 and cand['score95'][0]>.5
                      and contrasts['parent']['both']['change']>0 and contrasts['v7']['black']['change']>0)
    return report


def run(plan,path):
    assert plan['opponents']==['v7'] and plan['clock']==[180,2]
    for name,h in (plan['hashes']|plan['remoteHashes']).items():
        if grid.engine.digest(ROOT/name)!=h:raise ValueError('Changed input '+name)
    out=ROOT/plan['output']
    out.mkdir(exist_ok=False)
    field.save(out/'protocol.json',plan)
    setup(plan,out)
    lanes=base.setup_lanes(plan,out,path)
    (out/'slots').mkdir()
    (out/'slots'/'0').touch()
    (out/'startup-failures').mkdir()
    result=dict(packages=plan['packages'],ready=False)
    for stage in ('smoke','direct','repeat'):
        roster=list(base.specs(plan,stage))
        assert len(roster)==(8 if stage=='smoke' else 600)
        expected={s['id']:s for s in roster}
        with patch.object(field.jobs,'__file__',__file__):
            rows=field.jobs.execute(plan,path,stage,roster,lanes)
        assert len(rows)==len(expected)==len({r['id'] for r in rows})
        for row in rows:
            assert all(row[k]==v for k,v in expected[row['id']].items())
        report=summarize(plan,stage,rows)
        field.save(out/(stage+'-summary.json'),report)
        result[stage]=report
        field.save(out/'progress.json',result)
        print(stage,{arm:score['points'] for arm,score in report['scores'].items()},report['passed'],flush=True)
        if not report['passed']:
            result['stopped']=stage
            break
    result['ready']=result.get('repeat',{}).get('passed',False)
    for arm,name in package.NAMES.items():
        assert grid.engine.digest(out/name)==plan['packages'][arm]
    field.save(out/'startup-audit.json',grid.audit_starts(sorted(out.glob('*/*/startup.jsonl')),1))
    field.save(out/'result.json',result)


if __name__=='__main__':
    path=Path(sys.argv[1]).resolve()
    plan=field.read(path)
    limited=field.bank.shared.limited_bot
    with patch.object(field.bank.shared,'limited_bot',lambda parent,d,n,log:limited(parent,d,1,log)):
        if len(sys.argv)==2:
            with field.bank.compute_slot(plan['id']):run(plan,path)
        else:
            if len(list((ROOT/plan['output']/'startup-failures').iterdir()))>=2:
                raise RuntimeError('Repeated startup forfeits')
            game(plan,Path(sys.argv[2]))

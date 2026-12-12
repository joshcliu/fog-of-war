"""Freeze RC3 on Linux, test its mechanism, then run matched qualification."""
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

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.v8_color_sighting import study as rc2
from benchmarks.v8_sighting_refinement import build

base, field, grid = rc2.base, rc2.field, rc2.grid


def setup(plan, out):
    scratch = base.paths(plan)
    rc2.setup(dict(plan,candidateSha=build.PARENT_SHA),out)
    (out/'archive-checks.json').rename(out/'rc2-checks.json')
    (scratch/'combined').rename(scratch/'rc2')
    subprocess.run(['c++','-std=c++17','-O2',build.HERE/'contracts.cpp','-o',scratch/'contract'],check=True)
    subprocess.run([scratch/'contract'],check=True)
    build.compile_worker(out)
    previous = out / rc2.package.NAME
    archive = out / build.NAME
    sha = build.make_archive(previous,out,archive)
    duplicate = scratch / build.NAME
    assert build.make_archive(previous,out,duplicate)==sha
    dest = scratch/'combined'
    with ZipFile(archive) as z:
        z.extractall(dest)
    subprocess.run(['bash',dest/'build.sh'],cwd=scratch,stdout=subprocess.DEVNULL,check=True)
    env = base.scorer_env(dest,ROOT/plan['modelPython'])
    checks = {}
    for color in field.SIDES:
        checks[color] = base.check_native(color,[(scratch/'rc2/bin/brain',dest/'bin/stockfish14',env),
                                                 (dest/'bin/brain',dest/'bin/stockfish14',env)])
    receipt = dict(archive=sha, rc2=build.PARENT_SHA, v7=plan['release'], contracts=True, fixedWork=checks,
                   worker=grid.engine.digest(out/'brain'), sources={f.name:grid.engine.digest(f) for f in (out/'sources').iterdir()})
    field.save(out/'archive-checks.json',receipt)
    return sha


def command(plan, spec, side, out, dest):
    args = rc2.command(plan,dict(spec,arm='candidate' if spec['arm']=='parent' else spec['arm']),side,out,dest)
    if spec['arm']=='parent' and spec['color']==side:
        path = base.paths(plan)/'combined'
        args = [a.replace(str(path),str(path.with_name('rc2'))) for a in args]
    return args


def game(plan, dest):
    grid.ready(plan,dest)
    with patch.object(field,'command',command):
        field.play(plan,dest)
    row = field.read(dest/'audited.json')
    work = Counter()
    for side in field.SIDES:
        seat = row['arm'] if side==row['color'] else 'v7'
        uses_sight = side=='white' and seat in ('candidate','parent')
        uses_refine = uses_sight and seat=='candidate'
        trace = dest/(side+'.jsonl.gz')
        if not trace.exists():
            assert row['forfeit']
            continue
        with gzip.open(trace,'rt') as stream:
            for t in map(json.loads,stream):
                if 'beliefSeconds' in t:
                    assert bool(t.get('combinedBelief'))==uses_sight
                if t['decisionSource']!='search':
                    continue
                assert t['tacticalEnabled'] and ('sightCalls' in t)==uses_sight
                assert ('refineBudget' in t)==uses_refine
                if side!=row['color']:
                    continue
                work['searches']+=1
                for key in ('iterations','beliefSeconds','searchSeconds','sightDirected'):
                    work[key]+=t.get(key,0)
                if uses_refine:
                    passes, budget = t['refinePasses'], t['refineBudget']
                    assert 0 <= budget <= .25 and (not budget or t['sightDirected']>0)
                    assert not passes or budget>0
                    assert not t['refineChanged'] or passes>0
                    # choice is the native policy decision; the supervisor may separately verify it.
                    assert bool(t['refineChanged'])==(t['beforeRefinement']!=t['choice'])
                    work['eligibleTurns']+=budget>0
                    work['refinedTurns']+=passes>0
                    work['changedNativeMoves']+=t['refineChanged']
                    work['refinePasses']+=passes
                    work['refineSeconds']+=t['refineSeconds']
    row['work']=dict(work)
    field.save(dest/'audited.json',row)
    if row['forfeit'] and (row['plies']==0 or 'startup' in row['reason'].lower()):
        field.save(ROOT/plan['output']/'startup-failures'/(row['id']+'.json'),row)


def report_stage(plan,rows,stage):
    rng=random.Random(plan['bootstrapSeed'])
    main=[r for r in rows if r['arm']!='parent']
    scores, pairs=base.scores(plan,main)
    report=dict(scores=scores)
    clean=not any(r['forfeit'] for r in rows)
    candidate=scores['candidate-v7']
    if stage=='smoke':
        return dict(report,passed=clean and candidate['work'].get('refinedTurns',0)>0)
    points={(r['arm'],r['color'],r['seed']):r['points'] for r in rows}
    seeds=sorted({r['seed'] for r in rows})
    assert len(rows)==len(points)==5*len(seeds)==500
    assert sum(not r['opening'] for r in rows)==250
    report['matchedVsV7']=rc2.compare(plan,main,pairs)
    parent=[points['parent','white',s] for s in seeds]
    delta=[points['candidate','white',s]-p for s,p in zip(seeds,parent)]
    report['parentWhite']=dict(points=sum(parent),games=len(parent),
              change=statistics.mean(delta),paired95=base.ci(delta,rng))
    report['whiteByStart']={}
    for label,prescribed in [('natural',False),('prescribed',True)]:
        report['whiteByStart'][label]={k:sum(r['points'] for r in rows if r['arm']==k and r['color']=='white' and bool(r['opening'])==prescribed)
                                       for k in ('candidate','parent','v7')}
    report['passed']=clean and candidate['points']>=120 and candidate['score95'][0]>.5 and sum(delta)>0
    return report


def run(plan,path):
    assert plan['opponents']==['v7'] and plan['clock']==[180,2]
    for name,digest in (plan['hashes']|plan['remoteHashes']).items():
        if grid.engine.digest(ROOT/name)!=digest:
            raise ValueError('Changed study input '+name)
    out=ROOT/plan['output']
    out.mkdir(exist_ok=False)
    field.save(out/'protocol.json',plan)
    sha=setup(plan,out)
    lanes=base.setup_lanes(plan,out,path)
    (out/'slots').mkdir()
    (out/'slots'/'0').touch()
    (out/'startup-failures').mkdir()
    result=dict(archiveSha=sha,ready=False)
    for stage in ('smoke','direct','repeat'):
        roster=[s for s in base.specs(plan,stage) if s['arm']!='parent' or s['color']=='white']
        assert len(roster)==(4 if stage=='smoke' else 500)
        expected={s['id']:s for s in roster}
        with patch.object(field.jobs,'__file__',__file__):
            rows=field.jobs.execute(plan,path,stage,roster,lanes)
        assert len(rows)==len(expected)==len({r['id'] for r in rows})
        for r in rows:
            assert all(r[k]==v for k,v in expected[r['id']].items())
        summary=report_stage(plan,rows,stage)
        result[stage]=summary
        field.save(out/(stage+'-summary.json'),summary)
        field.save(out/'progress.json',result)
        print(stage,summary['scores']['candidate-v7']['points'],summary['passed'],flush=True)
        if not summary['passed']:
            result['stopped']=stage
            break
    result['ready']=result.get('repeat',{}).get('passed',False)
    field.save(out/'startup-audit.json',grid.audit_starts(sorted(out.glob('*/*/startup.jsonl')),1))
    assert grid.engine.digest(out/build.NAME)==sha
    field.save(out/'result.json',result)


if __name__=='__main__':
    path=Path(sys.argv[1]).resolve()
    plan=field.read(path)
    limited=field.bank.shared.limited_bot
    with patch.object(field.bank.shared,'limited_bot',lambda parent,d,n,log:limited(parent,d,1,log)):
        if len(sys.argv)==2:
            with field.bank.compute_slot(plan['id']):
                run(plan,path)
        else:
            if len(list((ROOT/plan['output']/'startup-failures').iterdir()))>=2:
                raise RuntimeError('Repeated startup forfeits')
            game(plan,Path(sys.argv[2]))

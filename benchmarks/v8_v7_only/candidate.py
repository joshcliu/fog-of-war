"""Independent direct and repeat matches for the frozen RC1 archive."""
import random
import statistics
from unittest.mock import patch
from benchmarks.v8_sighting_preparation import study as worker
from benchmarks.v8_sighting_preparation.study import (
    COMPONENTS, ROOT, ci, field, grid, scores, setup, setup_lanes, specs,
)


def run(p,path):
    for name,h in (p['hashes']|p['remoteHashes']).items():
        assert grid.engine.digest(ROOT/name)==h,name
    out=ROOT/p['output']
    out.mkdir(exist_ok=False)
    field.save(out/'protocol.json',p)
    setup(p,out)
    lanes=setup_lanes(p,out,path)
    (out/'slots').mkdir()
    (out/'slots'/'0').touch()
    (out/'startup-failures').mkdir()
    rng=random.Random(p['bootstrapSeed'])
    report=dict(candidate=p['candidateSha'],ready=False)
    for stage in ('smoke','direct','components','repeat'):
        if stage == 'repeat' and not report['directPassed']:
            break
        games=list(specs(p,stage))
        with patch.object(field.jobs,'__file__',worker.__file__):
            rows=field.jobs.execute(p,path,stage,games,lanes)
        expected={s['id']:s for s in games}
        assert len(expected)==len(rows)==len({r['id'] for r in rows})
        assert all(all(r[k]==v for k,v in expected[r['id']].items()) for r in rows)
        result,pairs=scores(p,rows)
        report[stage]=result
        if stage=='smoke':
            arm=result['combined-v7']
            field.save(out/'smoke-summary.json',arm)
            if arm['forfeits'] or not all(arm['work'].get(k,0)>0 for k in ('sightDirected','preparedRootsReused')):
                field.save(out/'result.json',dict(report,stopped='activation or operational smoke'))
                return
        if stage in ('direct','repeat'):
            arm=result['combined-v7']
            report[stage+'Passed']=arm['points']>=120 and arm['score95'][0]>.5 and not arm['forfeits']
        if stage=='components':
            d={}
            for a in COMPONENTS[:-1]:
                vals=[x-y for x,y in zip(pairs['combined','v7'],pairs[a,'v7'])]
                d[a]=dict(change=statistics.mean(vals),paired95=ci(vals,rng))
            interaction=[c-s-t+b for b,s,t,c in zip(*(pairs[a,'v7'] for a in COMPONENTS))]
            report['componentDifferences']=dict(combinedMinus=d,interaction=statistics.mean(interaction),interaction95=ci(interaction,rng))
        field.save(out/(stage+'-summary.json'),report)
        print(stage,{k:(v['points'],v['games']) for k,v in result.items()},flush=True)
    logs=sorted(out.glob('*/*/startup.jsonl'))
    field.save(out/'startup-audit.json',grid.audit_starts(logs,1))
    report['ready']=all(report.get(k) for k in ('directPassed','repeatPassed'))
    field.save(out/'result.json',report)

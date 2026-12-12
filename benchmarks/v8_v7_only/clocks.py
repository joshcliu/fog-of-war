"""Select a time allocation against v7 and confirm it on fresh v7 openings."""
import random
import shutil
import statistics
from unittest.mock import patch
from benchmarks.v8_timing_allocation import study as worker
from benchmarks.v8_timing_allocation.study import ROOT, base, build, digest, field, fixtures, setup


def run(p,path):
    for name,h in (p['hashes']|p['remoteHashes']).items():
        assert digest(ROOT/name)==h,name
    out=ROOT/p['output'];out.mkdir(exist_ok=False)
    field.save(out/'protocol.json',p)
    setup(p,out)
    lanes=base.setup_lanes(p,out,path)
    for sub in ('slots','startup-failures'):
        (out/sub).mkdir()
    (out/'slots'/'0').touch()
    rng=random.Random(p['bootstrapSeed'])
    selected=None
    report={'ready':False}
    for stage in ('smoke','tune','direct','repeat'):
        roster=list(fixtures(p,stage,selected))
        expected={s['id']:s for s in roster}
        with patch.object(field.jobs,'__file__',worker.__file__):
            rows=field.jobs.execute(p,path,stage,roster,lanes)
        assert len(expected)==len(rows)==len({r['id'] for r in rows})
        assert all(all(r[k]==v for k,v in expected[r['id']].items()) for r in rows)
        result,pairs=base.scores(p,rows)
        report[stage]=result
        field.save(out/(stage+'-scores.json'),result)
        if stage=='smoke':
            for arm in build.POLICIES:
                r=result[arm+'-v7']; w=r['work']
                required=['sightDirected','preparedRootsReused']
                if arm!='next':required.append('extraCurrentSeconds')
                if arm!='current':required.append('extraNextSeconds')
                if r['forfeits'] or not all(w.get(k,0)>0 for k in required):
                    report['stopped']='clock activation or playing safety'
                    break
            if 'stopped' in report:
                break
        elif stage=='tune':
            control=result['combined-v7']
            order=['adaptive','current','next']
            eligible=[]
            diff={}
            for arm in order:
                r=result[arm+'-v7']
                vals=[a-b for a,b in zip(pairs[arm,'v7'],pairs['combined','v7'])]
                diff[arm]=dict(change=statistics.mean(vals),paired95=base.ci(vals,rng))
                if (not control['forfeits'] and not r['forfeits'] and r['points']>=44
                        and r['points']>=control['points']+2):
                    eligible.append(arm)
            report['tuningDifferences']=diff
            if not eligible:
                report['stopped']='No schedule met the selection rule'
                break
            selected=max(eligible,key=lambda arm:result[arm+'-v7']['points'])
            chosen=base.paths(p)/f'fogitos-v8-timing-{selected}.zip'
            assert digest(chosen)==field.read(out/'timing-archives.json')['archives'][selected]
            # Save the exact file before evaluating it on any qualification opening.
            shutil.copy2(chosen,out/chosen.name)
            assert digest(out/chosen.name)==digest(chosen)
            report['winner']=dict(policy=selected,sha256=digest(chosen),archive=chosen.name)
            field.save(out/'locked-candidate.json',report['winner'])
        elif stage in ('direct','repeat'):
            r=result[selected+'-v7']
            if r['points']<120 or r['score95'][0]<=.5 or r['forfeits']:
                report['stopped']=stage+' threshold missed'
                break
            if stage=='repeat':
                report['ready']=True
        field.save(out/'progress.json',report)
    field.save(out/'startup-audit.json',base.grid.audit_starts(sorted(out.glob('*/*/startup.jsonl')),1))
    field.save(out/'result.json',report)

"""Qualify the new solver policies in v7-only matches."""
import random
import shutil
import statistics
import subprocess
from unittest.mock import patch
from zipfile import ZipFile
from benchmarks.v8_policy_alternatives import playing as worker
from benchmarks.v8_policy_alternatives.playing import (
    ARMS, ROOT, base, build, digest, field, fixtures, flags, pack, probe,
)


def run(p,path):
    for name,h in (p['hashes']|p['remoteHashes']).items():assert digest(ROOT/name)==h,name
    out=ROOT/p['output'];out.mkdir(exist_ok=False)
    field.save(out/'protocol.json',p)
    work=base.paths(p);work.mkdir(parents=True,exist_ok=False)
    receipt=build(out)
    python=ROOT/p['modelPython'];engine=ROOT/p['stockfish']
    env=base.scorer_env(ROOT,python)|flags('filter')
    env['FOW_PRIOR_MODEL']=str(ROOT/p['frozenExperiment']/'model')
    receipt['parity']={s:base.check_native(s,[(b,engine,env) for b in (base.package.BUILD/'brain',out/'brain')])
                       for s in field.SIDES}
    field.save(out/'build.json',receipt)
    diagnostic=probe(p,out,engine,python)
    field.save(out/'diagnostic.json',diagnostic)
    passing=[a for a in ARMS[1:] if diagnostic['eligible'][a]]
    if not passing:
        field.save(out/'result.json',dict(status='No private replay activation',games=0,ready=False))
        return
    parent=work/base.v7.NAME
    assert base.v7.build(parent)==base.package.PARENT
    archives={'v7':(parent,base.package.PARENT)}
    for a in ['filter',*passing]:
        archive=work/f'fogitos-v8-policy-{a}.zip'
        archives[a]=(archive,pack(parent,archive,out/'brain',out/'sources',a))
    for name,(archive,h) in archives.items():
        dest=work/name
        with ZipFile(archive) as z:z.extractall(dest)
        subprocess.run(['bash',dest/'build.sh'],check=True,stdout=subprocess.DEVNULL)
    field.save(out/'packages.json',{a:h for a,(_,h) in archives.items()})
    lanes=base.setup_lanes(p,out,path)
    for sub in ('slots','startup-failures'):(out/sub).mkdir()
    (out/'slots'/'0').touch()
    rng=random.Random(p['bootstrapSeed']); winner=None
    report=dict(ready=False)
    for stage in ('smoke','screen','direct','repeat'):
        rowspec=list(fixtures(p,stage,winner))
        if stage in ('smoke','screen'):
            rowspec=[s for s in rowspec if s['arm'] in archives]
        with patch.object(field.jobs,'__file__',worker.__file__):
            rows=field.jobs.execute(p,path,stage,rowspec,lanes)
        keyed={s['id']:s for s in rowspec}
        assert len(keyed)==len(rows)==len({r['id'] for r in rows})
        assert all(all(r[k]==v for k,v in keyed[r['id']].items()) for r in rows)
        scores,pairs=base.scores(p,rows)
        report[stage]=scores
        field.save(out/(stage+'-scores.json'),scores)
        if stage=='smoke' and any(r['forfeit'] for r in rows):
            report['stop']='packaged player safety';break
        if stage=='screen':
            control=scores['filter-v7']
            eligible=[]
            report['screenDifferences']={}
            for a in passing:
                r=scores[a+'-v7']
                delta=[x-y for x,y in zip(pairs[a,'v7'],pairs['filter','v7'])]
                report['screenDifferences'][a]=dict(delta=statistics.mean(delta),paired95=base.ci(delta,rng))
                if not control['forfeits'] and not r['forfeits'] and r['points']>=max(44,control['points']+2):
                    eligible.append(a)
            if not eligible:report['stop']='screen';break
            winner=max(eligible,key=lambda a:scores[a+'-v7']['points'])
            archive,h=archives[winner];shutil.copy2(archive,out/archive.name)
            assert digest(out/archive.name)==h
            field.save(out/'locked.json',dict(arm=winner,archive=archive.name,sha256=h))
        if stage in ('direct','repeat'):
            r=scores[winner+'-v7']
            if r['points']<120 or r['score95'][0]<=.5 or r['forfeits']:
                report['stop']=stage;break
            if stage=='repeat':report['ready']=True
        field.save(out/'progress.json',report)
    field.save(out/'startup-audit.json',base.grid.audit_starts(sorted(out.glob('*/*/startup.jsonl')),1))
    field.save(out/'result.json',report)

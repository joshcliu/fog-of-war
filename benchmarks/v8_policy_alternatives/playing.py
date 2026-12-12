"""Freeze an opt-in Linux player and compare it with the submitted archive in parallel lanes."""
from collections import Counter
import gzip
import json
from pathlib import Path
import random
import shutil
import statistics
import subprocess
import sys
from unittest.mock import patch
from zipfile import ZipFile

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.v8_policy_alternatives.build import build, ARMS, digest, replace_once
from benchmarks.v8_policy_alternatives.probe import flags,probe
from benchmarks.v8_sighting_preparation import study as base
from benchmarks.v8_timing_allocation.study import fixtures
field=base.field


def pack(parent,dest,worker,src,arm):
    assert digest(parent)==base.package.PARENT and worker.read_bytes()[:4]==b'\x7fELF'
    env=flags(arm)
    with ZipFile(parent) as z:
        data={n:z.read(n) for n in z.namelist() if not n.startswith('native/') and n!='SHA256SUMS'}
    data.update({'native/'+f.name:f.read_bytes() for f in src.iterdir() if f.is_file()})
    data['bin/brain']=worker.read_bytes()
    marker='        FOW_TACTICAL32="tactical",'
    inserts=''.join(f'        {k}="{v}",\n' for k,v in env.items() if k.startswith('FOGITOS_'))
    data['launch.py']=replace_once(data['launch.py'].decode(),marker,inserts+marker).replace(
        'checkpoint="fogitos-tactical32"',f'checkpoint="v8-policy-{arm}"').encode()
    data['candidate.json']=(json.dumps(dict(arm=arm,parent=base.package.PARENT,worker=digest(worker),flags=env),
        sort_keys=True)+'\n').encode()
    data['README.md']=(f'# Fogitos v8 policy experiment ({arm})\n\nLinux x86-64, Python and NumPy. '
        'Run bash build.sh and then ./run.sh. See candidate.json for the frozen playing flags.\n').encode()
    data['SHA256SUMS']=''.join(f'{base.package.sha(raw)}  {n}\n' for n,raw in sorted(data.items())).encode()
    from zipfile import ZipInfo
    with ZipFile(dest,'x') as z:
        for name,raw in sorted(data.items()):
            info=ZipInfo(name,(2026,11,24,0,0,0));info.create_system=3
            info.external_attr=(0o100755 if name.startswith('bin/') or name.endswith('.sh') else 0o100644)<<16
            z.writestr(info,raw)
    with ZipFile(dest) as z:
        assert z.testzip() is None and dest.stat().st_size<=128*1024**2
    return digest(dest)


def command(p,s,side,out,dest):
    mode=s['arm'] if side==s['color'] else s['opponent']
    if mode in ARMS:
        argv=base.command(p,dict(s,arm='combined'),side,out,dest)
        work=base.paths(p)
        rename={str(work/'combined'):str(work/mode),str(work/'combined'/'run.sh'):str(work/mode/'run.sh')}
        argv=[rename.get(a,a) for a in argv]
    else: argv=base.command(p,s,side,out,dest)
    assert argv[0]=='env'
    return [argv[0],'-u','FOGITOS_PRIVATE_INITIAL','-u','FOGITOS_AVERAGE_SETTLED',*argv[1:]]


def game(p,dest):
    base.grid.ready(p,dest)
    with patch.object(field,'command',command):
        field.play(p,dest)
    row=field.read(dest/'audited.json')
    usage=Counter()
    for side in field.SIDES:
        name=row['arm'] if side==row['color'] else row['opponent']
        path=dest/(side+'.jsonl.gz')
        if name not in (*ARMS,'v7') or not path.is_file():continue
        with gzip.open(path,'rt') as f:
            for t in map(json.loads,f):
                if t['decisionSource']!='search':continue
                assert t['tacticalEnabled'] and bool(t.get('combinedBelief'))==(name!='v7')
                assert ('splitInitializations' in t)==(name in ('initial','both'))
                assert ('settledPasses' in t)==(name in ('settled','both'))
                assert 'sightCalls' not in t and 'nightMode' not in t
                if side==row['color']:
                    usage['turns']+=1
                    for k in ('splitInitializations','settledPasses','settledChanged','searchSeconds','iterations'):
                        usage[k]+=t.get(k,0)
    row['work']=dict(usage)
    field.save(dest/'audited.json',row)
    if row['forfeit'] and (not row['plies'] or 'startup' in row['reason'].lower()):
        field.save(ROOT/p['output']/'startup-failures'/(row['id']+'.json'),row)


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
    for stage in ('smoke','screen','direct','transfer','repeat'):
        rowspec=list(fixtures(p,stage,winner))
        if stage in ('smoke','screen'):
            rowspec=[s for s in rowspec if s['arm'] in archives]
        with patch.object(field.jobs,'__file__',__file__):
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
            if stage=='direct':
                with patch.object(field,'build',lambda *_:None),patch.object(field,'sha',digest):
                    installed=field.install(p,out)
                assert all(installed[k]==v for k,v in p['adapterHashes'].items())
            if stage=='repeat':report['ready']=True
        if stage=='transfer':
            diffs={o:[x-y for x,y in zip(pairs[winner,o],pairs['v7',o])] for o in p['panels'][stage]['opponents']}
            pooled=list(map(statistics.mean,zip(*diffs.values())))
            ci=base.ci(pooled,rng)
            report['transferDifferences']=dict(paired95=ci,delta=statistics.mean(pooled),
                perOpponent={o:dict(delta=statistics.mean(v),paired95=base.ci(v,rng)) for o,v in diffs.items()})
            if ci[0]<=0 or any(statistics.mean(v)<0 for v in diffs.values()) or any(r['forfeit'] for r in rows):
                report['stop']='transfer';break
        field.save(out/'progress.json',report)
    field.save(out/'startup-audit.json',base.grid.audit_starts(sorted(out.glob('*/*/startup.jsonl')),1))
    field.save(out/'result.json',report)


if __name__=='__main__':
    path=Path(sys.argv[1]).resolve();p=field.read(path)
    limit=field.bank.shared.limited_bot
    with patch.object(field.bank.shared,'limited_bot',lambda parent,d,n,log:limit(parent,d,1,log)):
        if len(sys.argv)==2:
            with field.bank.compute_slot(p['id']):run(p,path)
        else:
            if len(list((ROOT/p['output']/'startup-failures').iterdir()))>=2:raise RuntimeError('Review startup failures')
            game(p,Path(sys.argv[2]))

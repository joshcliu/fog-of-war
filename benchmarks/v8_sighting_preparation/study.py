"""Package-to-package v8 qualification on frozen direct, component and transfer panels."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import gzip
import json
import os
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
from benchmarks.v6_tactical_sampler import package_release as v7
from benchmarks.v6_tactical_sampler.verify_release import check_native, check_scores, scorer_env
from benchmarks.v7_overnight_field.continuation import command as previous_command
from benchmarks.v7_fresh_grid import study as grid
from benchmarks.v8_sighting_preparation import package

field=grid.field
HERE=Path(__file__).resolve().parent
COMPONENTS=('filter','sight','prepare','combined')


def paths(p):
    return ROOT/'.build'/(p['id']+'-players')


def setup(p,out):
    scratch=paths(p)
    scratch.mkdir(parents=True,exist_ok=False)
    parent=scratch/v7.NAME
    assert v7.build(parent)==package.PARENT
    candidate=scratch/package.NAME
    assert package.build(parent,candidate)==p['candidateSha']
    report={}
    python=ROOT/p['modelPython']
    for name,archive in [('combined',candidate),('v7',parent)]:
        dest=scratch/name
        with ZipFile(archive) as z:
            z.extractall(dest)
        subprocess.run(['bash',dest/'build.sh'],cwd=scratch,stdout=subprocess.DEVNULL,check=True)
        native=package.BUILD if name=='combined' else ROOT/p['frozenExperiment']
        pack=scorer_env(dest,python)
        source=scorer_env(ROOT,python)
        source['FOW_PRIOR_MODEL']=str(ROOT/p['frozenExperiment']/'model')
        if name=='combined':
            pack.update(package.FLAGS)
            source.update(package.FLAGS)
        report[name]={}
        for side in field.SIDES:
            assert check_scores(name,pack,side,scratch)==check_scores('source',source,side,scratch)
            report[name][side]=check_native(side,[(native/'brain',ROOT/p['stockfish'],source),
                (dest/'bin/brain',dest/'bin/stockfish14',pack)])
    field.save(out/'archive-checks.json',dict(parent=package.PARENT,candidate=p['candidateSha'],checks=report))


def command(p,s,side,out,dest):
    focal=side==s['color']
    mode=s['arm'] if focal else s['opponent']
    if mode in ('v6','greedy','misty'):
        return previous_command(p,dict(s,mode='v7'),side,out,dest)
    python=ROOT/p['modelPython']
    archive=paths(p)/('v7' if mode=='v7' else 'combined')
    # Each player starts with its own env. Prefix mode enters the very same launch.py.
    clean=['env','-u','FOGITOS_EXACT_BELIEF','-u','FOGITOS_PRICE_SIGHTING','-u','FOGITOS_NIGHT']
    args=['--seed',str(s[side+'Seed']),'--metrics',str(dest/(side+'.jsonl'))]
    if s['opening']:
        return [*clean,str(python),'-I','-S','-B',str(HERE/'opening_adapter.py'),str(archive),mode,*args,'--laboratory']
    assert mode in ('combined','v7')
    return [*clean,'PATH='+str(python.parent)+os.pathsep+os.environ['PATH'],'bash',str(archive/'run.sh'),*args]


def game(p,dest):
    grid.ready(p,dest)
    with patch.object(field,'command',command):
        field.play(p,dest)
    r=field.read(dest/'audited.json')
    counts=Counter()
    for side in field.SIDES:
        mode=r['arm'] if r['color']==side else r['opponent']
        log=dest/(side+'.jsonl.gz')
        if mode in ('greedy','misty','v6'):
            continue
        if not log.exists():
            assert r['forfeit']
            continue
        with gzip.open(log,'rt') as f:
            for t in map(json.loads,f):
                if t['decisionSource']!='search':
                    continue
                assert t['tacticalEnabled']
                assert bool(t.get('combinedBelief'))==(mode!='v7')
                assert ('sightCalls' in t)==(mode in ('sight','combined'))
                assert t.get('nightMode')==('prepare' if mode in ('prepare','combined') else None)
                if mode in ('prepare','combined'):
                    assert t['move']==t['nativeMove'] and not t['verificationChanged']
                if r['color']==side:
                    counts['searches']+=1
                    for k in ('sightDirected','preparedRootsReused','conditionalEdges','iterations','searchSeconds','beliefSeconds'):
                        counts[k]+=t.get(k,0)
    r['work']=dict(counts)
    field.save(dest/'audited.json',r)
    if r['forfeit'] and (not r['plies'] or 'startup' in r['reason'].lower()):
        field.save(ROOT/p['output']/'startup-failures'/(r['id']+'.json'),r)


def specs(p,stage):
    panel=p['panels'][stage]
    used=list(panel['openings'])
    if stage in ('direct','repeat'):
        used=[[] for _ in range(50)]+used
    phases=dict(p,openings=used,firstSeed=panel['firstSeed'],opponents=panel['opponents'])
    for s in field.fixture(phases,'match'):
        if s['arm']!='challenger':
            continue
        for arm in panel['arms']:
            yield dict(s,stage=stage,arm=arm,id=f"{stage}-{s['opponent']}-{s['seed']}-{arm}-{s['color']}")


def ci(values,rng):
    n=len(values)
    draws=sorted(sum(rng.choices(values,k=n))/n for _ in range(10000))
    return [draws[249],draws[9749]]


def scores(p,rows):
    rng=random.Random(p['bootstrapSeed'])
    by={}
    pairs={}
    for arm,opp in sorted({(r['arm'],r['opponent']) for r in rows}):
        group=[r for r in rows if r['arm']==arm and r['opponent']==opp]
        cells={(r['seed'],r['color']):r['points'] for r in group}
        seeds=sorted({r['seed'] for r in group})
        assert len(cells)==len(group)==2*len(seeds)
        pairs[arm,opp]=[statistics.mean(cells[s,c] for c in field.SIDES) for s in seeds]
        total=Counter(r['points'] for r in group)
        work=Counter()
        for r in group:
            work.update(r['work'])
        by[arm+'-'+opp]=dict(games=len(group),points=sum(cells.values()),wdl=[total[n] for n in (1,.5,0)],
            score95=ci(pairs[arm,opp],rng),colors={c:sum(cells[s,c] for s in seeds) for c in field.SIDES},
            startTypes={kind:[sum(r['points'] for r in group if bool(r['opening'])==forced),
                              sum(bool(r['opening'])==forced for r in group)] for kind,forced in [('natural',False),('varied',True)]},
            forfeits=[r['id'] for r in group if r['forfeit']],work=dict(work))
    return by,pairs


def setup_lanes(p,out,path):
    allocation=field.bank.shared.hardware(p['resources'],p['resources']['maximumWorkers'])
    lanes=field.bank.shared.bounded.LANES=allocation['lanes']
    def check(i):
        dest=out/'isolation'/str(i)
        dest.mkdir(parents=True)
        return field.bank.shared.bounded.run_logged([sys.executable,'-Bu',__file__,path,'--lane',dest],dest/'worker',i,timeout=200)
    with ThreadPoolExecutor(max_workers=len(lanes)) as pool:
        checks=list(pool.map(check,range(len(lanes))))
    valid=[lane for lane,result in zip(lanes,checks) if result['returncode']==0]
    field.save(out/'allocation.json',dict(allocation,qualifiedLanes=valid))
    if not valid:
        raise RuntimeError('No qualified CPU lanes')
    field.bank.shared.bounded.LANES=valid
    return valid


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
    for stage in ('smoke','direct','components','transfer','repeat'):
        if stage=='transfer':
            if not report['directPassed']:
                break
            with patch.object(field,'build',lambda *_:None),patch.object(field,'sha',grid.engine.digest):
                shutil.copyfile(package.BUILD/'brain',out/'brain')
                shutil.copytree(package.BUILD/'sources',out/'sources')
                installed=field.install(p,out)
                assert all(installed[k]==v for k,v in p['adapterHashes'].items())
        if stage=='repeat' and not report['transferPassed']:
            break
        games=list(specs(p,stage))
        with patch.object(field.jobs,'__file__',__file__):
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
        if stage=='transfer':
            differences={}
            vectors=[]
            for opp in p['panels'][stage]['opponents']:
                v=[a-b for a,b in zip(pairs['combined',opp],pairs['v7',opp])]
                differences[opp]=dict(delta=statistics.mean(v),paired95=ci(v,rng))
                vectors.append(v)
            pooled=list(map(statistics.mean,zip(*vectors)))
            field95=ci(pooled,rng)
            report['transferDifferences']=dict(perOpponent=differences,mean=statistics.mean(pooled),paired95=field95)
            report['transferPassed']=field95[0]>0 and min(v['delta'] for v in differences.values())>=0 and not any(r['forfeit'] for r in rows)
        field.save(out/(stage+'-summary.json'),report)
        print(stage,{k:(v['points'],v['games']) for k,v in result.items()},flush=True)
    logs=sorted(out.glob('*/*/startup.jsonl'))
    field.save(out/'startup-audit.json',grid.audit_starts(logs,1))
    report['ready']=all(report.get(k) for k in ('directPassed','transferPassed','repeatPassed'))
    field.save(out/'result.json',report)


if __name__=='__main__':
    path=Path(sys.argv[1]).resolve()
    p=field.read(path)
    limited=field.bank.shared.limited_bot
    with patch.object(field.bank.shared,'limited_bot',lambda parent,d,n,log:limited(parent,d,1,log)):
        if len(sys.argv)==2:
            with field.bank.compute_slot(p['id']):
                run(p,path)
        elif sys.argv[2]=='--lane':
            d=Path(sys.argv[3])
            with patch.object(field.prior.isolated_bank_study,'ObservedStops',field.prior.PatientStops):
                field.prior.isolated_bank_study.lane_contract(d)
            for i in range(2):
                trial=d/f'uci-{i}'
                trial.mkdir()
                grid.ready(p,trial)
        else:
            if len(list((ROOT/p['output']/'startup-failures').iterdir()))>=2:
                raise RuntimeError('Two startup forfeits. Stop admissions for review.')
            game(p,Path(sys.argv[2]))

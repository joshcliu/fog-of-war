"""Compare time allocation inside one combined player. Lock one candidate before fresh matches."""
from collections import Counter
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
from benchmarks.v8_sighting_preparation import study as base
from benchmarks.v8_timing_allocation import build
from benchmarks.v7_overnight_field.build import digest

field=base.field


def setup(p,out):
    base.setup(p,out)
    scratch=base.paths(p)
    work=scratch/'timing-build'
    work.mkdir()
    source=build.native(work)
    binaries={}
    parent=scratch/base.package.NAME
    assert digest(parent)==p['candidateSha']
    for policy in build.POLICIES:
        archive=scratch/f'fogitos-v8-timing-{policy}.zip'
        binaries[policy]=build.archive(parent,archive,policy,source,work/'brain')
        dest=scratch/policy
        with ZipFile(archive) as z:
            z.extractall(dest)
        subprocess.run(['bash',dest/'build.sh'],check=True,stdout=subprocess.DEVNULL)
    # Fixed-work play must still match RC1 with budget adaptation inactive.
    combined=scratch/'combined'
    pack=base.scorer_env(combined,ROOT/p['modelPython'])|base.package.FLAGS
    checks={side:base.check_native(side,[(x,combined/'bin/stockfish14',pack)
                 for x in (work/'brain',combined/'bin/brain')]) for side in field.SIDES}
    field.save(out/'timing-archives.json',dict(archives=binaries,checks=checks,brain=digest(work/'brain')))


def command(p,s,side,out,dest):
    mode=s['arm'] if s['color']==side else s['opponent']
    if mode in build.POLICIES:
        argv=base.command(p,dict(s,arm='combined'),side,out,dest)
        archive=base.paths(p)
        argv=[str(archive/mode) if a==str(archive/'combined') else
              str(archive/mode/'run.sh') if a==str(archive/'combined'/'run.sh') else a for a in argv]
    else:
        argv=base.command(p,s,side,out,dest)
    if argv[0]!='env':
        raise ValueError('Expected isolated player environment')
    return argv[:1]+['-u','FOGITOS_V8_ALLOCATION']+argv[1:]


def game(p,dest):
    base.grid.ready(p,dest)
    with patch.object(field,'command',command):
        field.play(p,dest)
    row=field.read(dest/'audited.json')
    work=Counter()
    for side in field.SIDES:
        mode=row['arm'] if row['color']==side else row['opponent']
        log=dest/(side+'.jsonl.gz')
        if mode in ('misty','greedy','v6') or not log.is_file():
            continue
        with gzip.open(log,'rt') as f:
            for turn in map(json.loads,f):
                if turn['decisionSource']!='search':
                    continue
                assert turn['tacticalEnabled']
                assert bool(turn.get('combinedBelief'))==(mode!='v7')
                assert turn.get('budgetPolicy')==(mode if mode in build.POLICIES else None)
                if mode=='v7':
                    continue
                assert turn['move']==turn['nativeMove'] and turn['nightMode']=='prepare' and 'sightCalls' in turn
                if mode in build.POLICIES:
                    current,future=turn['extraCurrentSeconds'],turn['extraNextSeconds']
                    assert min(current,future)>=0 and current+future<=1.00001
                    assert mode!='current' or future==0
                    assert mode!='next' or current==0
                    assert turn['matchedPrepared']<=turn['priorPrepared']
                    assert turn['nightEligible'] or current+future==0
                work['searches']+=1
                for k in ('sightDirected','preparedRootsReused','conditionalEdges','iterations','afterSearchSeconds',
                          'searchSeconds','beliefSeconds','extraCurrentSeconds','extraNextSeconds','matchedPrepared','priorPrepared'):
                    work[k]+=turn.get(k,0)
    row['work']=dict(work)
    field.save(dest/'audited.json',row)
    if row['forfeit'] and (not row['plies'] or 'startup' in row['reason'].lower()):
        field.save(ROOT/p['output']/'startup-failures'/(row['id']+'.json'),row)


def fixtures(p,stage,selected=None):
    panel=p['panels'][stage]
    # Half the opening blocks are from the natural start with independent seeds.
    lines=[[] for _ in range(panel['natural'])]+panel['openings']
    q=dict(p,openings=lines,firstSeed=panel['firstSeed'],opponents=panel['opponents'])
    for s in field.fixture(q,'match'):
        if s['arm']!='challenger':
            continue
        for name in panel['arms']:
            arm=selected if name=='winner' else name
            if arm is None:
                raise ValueError('Winner must be locked before qualification')
            yield dict(s,stage=stage,arm=arm,id=f"{stage}-{s['opponent']}-{s['seed']}-{arm}-{s['color']}")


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
    for stage in ('smoke','tune','direct','transfer','repeat'):
        roster=list(fixtures(p,stage,selected))
        expected={s['id']:s for s in roster}
        with patch.object(field.jobs,'__file__',__file__):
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
            if stage=='direct':
                shutil.copy2(base.paths(p)/selected/'bin/brain',out/'brain')
                shutil.copytree(base.paths(p)/selected/'native',out/'sources')
                with patch.object(field,'build',lambda *_:None),patch.object(field,'sha',digest):
                    installed=field.install(p,out)
                assert all(installed[k]==v for k,v in p['adapterHashes'].items())
        elif stage=='transfer':
            diffs={}
            for rival in p['panels'][stage]['opponents']:
                diffs[rival]=[a-b for a,b in zip(pairs[selected,rival],pairs['v7',rival])]
            groups=list(map(statistics.mean,zip(*diffs.values())))
            interval=base.ci(groups,rng)
            report['fieldGain']=dict(mean=statistics.mean(groups),paired95=interval,
                opponents={k:dict(mean=statistics.mean(v),paired95=base.ci(v,rng)) for k,v in diffs.items()})
            if min(map(statistics.mean,diffs.values()))<0 or interval[0]<=0 or any(r['forfeit'] for r in rows):
                report['stopped']='field transfer threshold missed'
                break
        field.save(out/'progress.json',report)
    field.save(out/'startup-audit.json',base.grid.audit_starts(sorted(out.glob('*/*/startup.jsonl')),1))
    field.save(out/'result.json',report)


if __name__=='__main__':
    path=Path(sys.argv[1]).resolve(); p=field.read(path)
    limited=field.bank.shared.limited_bot
    with patch.object(field.bank.shared,'limited_bot',lambda parent,d,n,log:limited(parent,d,1,log)):
        if len(sys.argv)==2:
            with field.bank.compute_slot(p['id']):
                run(p,path)
        elif sys.argv[2]=='--lane':
            with patch.object(field.prior.isolated_bank_study,'ObservedStops',field.prior.PatientStops):
                field.prior.isolated_bank_study.lane_contract(Path(sys.argv[3]))
            for i in range(2):
                trial=Path(sys.argv[3])/f'uci-{i}';trial.mkdir()
                base.grid.ready(p,trial)
        else:
            if len(list((ROOT/p['output']/'startup-failures').iterdir()))>=2:
                raise RuntimeError('Two startup forfeits; review admissions')
            game(p,Path(sys.argv[2]))

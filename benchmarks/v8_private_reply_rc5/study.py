"""Qualify a packaged White reply-selection change against RC2 and submitted v7."""
from collections import Counter
import gzip
import json
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.v8_sighting_refinement import study as prior
from benchmarks.v8_private_reply_rc5 import build

base, field, grid = prior.base, prior.field, prior.grid


def setup(plan, out):
    scratch = base.paths(plan)
    prior.rc2.setup(dict(plan,candidateSha=build.PARENT_SHA),out)
    (out/'archive-checks.json').rename(out/'rc2-checks.json')
    (scratch/'combined').rename(scratch/'rc2')
    build.compile_worker(out)
    rc2 = out/prior.rc2.package.NAME
    archive = out/build.NAME
    digest = build.archive(rc2,out,archive)
    assert build.archive(rc2,out,scratch/build.NAME) == digest
    dest = scratch/'combined'
    with ZipFile(archive) as z:z.extractall(dest)
    subprocess.run(['bash',dest/'build.sh'],cwd=scratch,stdout=subprocess.DEVNULL,check=True)
    env = base.scorer_env(dest,ROOT/plan['modelPython'])
    checks = {}
    for side in field.SIDES:
        checks[side]=base.check_native(side,[(scratch/'rc2/bin/brain',dest/'bin/stockfish14',env),
                                             (dest/'bin/brain',dest/'bin/stockfish14',env)])
    assert grid.engine.digest(dest/'bin/brain-black')==prior.rc2.package.BLACK_SHA
    field.save(out/'archive-checks.json',dict(archive=digest,parent=build.PARENT_SHA,v7=plan['release'],
                white=grid.engine.digest(dest/'bin/brain-white'),black=prior.rc2.package.BLACK_SHA,
                contracts=True,fixedWork=checks))
    return digest


def play(plan,dest):
    grid.ready(plan,dest)
    with patch.object(field,'command',prior.command):field.play(plan,dest)
    row = field.read(dest/'audited.json')
    counts = Counter()
    for side in field.SIDES:
        focal = side==row['color']
        sight = focal and side=='white' and row['arm'] in ('candidate','parent')
        private = sight and row['arm']=='candidate'
        log = dest/(side+'.jsonl.gz')
        if not log.exists():
            assert row['forfeit']
            continue
        with gzip.open(log,'rt') as stream:
            for turn in map(json.loads,stream):
                if 'beliefSeconds' in turn:assert bool(turn.get('combinedBelief'))==sight
                if turn['decisionSource']!='search':continue
                assert turn['tacticalEnabled'] and ('sightCalls' in turn)==sight
                assert ('siblingChecks' in turn)==private
                if private:
                    assert 0<=turn['siblingExpansions']<=turn['siblingChanges']<=turn['siblingChecks']
                    assert turn['siblingExpansions']<=turn['sightDirected']
                if focal:
                    counts['searches']+=1
                    for key in ('siblingChecks','siblingChanges','siblingExpansions','sightDirected',
                                'iterations','beliefSeconds','searchSeconds'):
                        counts[key]+=turn.get(key,0)
    row['work']=dict(counts)
    field.save(dest/'audited.json',row)
    if row['forfeit'] and (row['plies']==0 or 'startup' in row['reason'].lower()):
        field.save(ROOT/plan['output']/'startup-failures'/(row['id']+'.json'),row)


def run(plan,path):
    assert plan['clock']==[180,2] and plan['opponents']==['v7']
    for f,d in (plan['hashes']|plan['remoteHashes']).items():
        if grid.engine.digest(ROOT/f)!=d:raise ValueError('File differs from protocol: '+f)
    out=ROOT/plan['output']
    out.mkdir(exist_ok=False)
    field.save(out/'protocol.json',plan)
    digest=setup(plan,out)
    lanes=base.setup_lanes(plan,out,path)
    (out/'startup-failures').mkdir()
    (out/'slots').mkdir()
    (out/'slots/0').touch()
    progress=dict(archiveSha=digest,ready=False)
    for stage in ('smoke','direct','repeat'):
        roster=[s for s in base.specs(plan,stage) if s['arm']!='parent' or s['color']=='white']
        expected={s['id']:s for s in roster}
        assert len(expected)==len(roster)==(8 if stage=='smoke' else 500)
        with patch.object(field.jobs,'__file__',__file__):
            rows=field.jobs.execute(plan,path,stage,roster,lanes)
        assert len(rows)==len({r['id'] for r in rows})==len(expected)
        for r in rows:assert all(r[k]==v for k,v in expected[r['id']].items())
        if stage=='smoke':
            scores,_=base.scores(plan,rows)
            work=scores['candidate-v7']['work']
            report=dict(scores=scores,passed=not any(r['forfeit'] for r in rows) and work.get('siblingExpansions',0)>0)
        else:
            report=prior.report_stage(plan,rows,stage)
            report['passed']=bool(report['passed'] and report['matchedVsV7']['both']['change']>0
                                  and report['scores']['candidate-v7']['work'].get('siblingExpansions',0)>0)
        progress[stage]=report
        field.save(out/(stage+'-summary.json'),report)
        field.save(out/'progress.json',progress)
        print(stage,report['scores']['candidate-v7']['points'],report['passed'],flush=True)
        if not report['passed']:
            progress['stopped']=stage
            break
    progress['ready']=progress.get('repeat',{}).get('passed',False)
    field.save(out/'startup-audit.json',grid.audit_starts(sorted(out.glob('*/*/startup.jsonl')),1))
    assert grid.engine.digest(out/build.NAME)==digest
    field.save(out/'result.json',progress)


if __name__=='__main__':
    path=Path(sys.argv[1]).resolve()
    plan=field.read(path)
    limited=field.bank.shared.limited_bot
    with patch.object(field.bank.shared,'limited_bot',lambda parent,d,n,log:limited(parent,d,1,log)):
        if len(sys.argv)==2:
            with field.bank.compute_slot(plan['id']):run(plan,path)
        else:
            if len(list((ROOT/plan['output']/'startup-failures').iterdir()))>=2:raise RuntimeError('Repeated startup forfeits')
            play(plan,Path(sys.argv[2]))

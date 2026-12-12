"""Paired color-specific candidate and v7 self-play at the native 180+2 clock."""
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
sys.path.insert(0, str(ROOT))
from benchmarks.v8_color_sighting import package
from benchmarks.v8_sighting_preparation import study as base
from benchmarks.v7_fresh_grid import study as grid

field = base.field


def setup(plan, out):
    scratch = base.paths(plan)
    scratch.mkdir(parents=True, exist_ok=False)
    parent = scratch / base.v7.NAME
    candidate = out / package.NAME
    assert base.v7.build(parent) == plan['release'] == package.PARENT
    assert package.build(parent, candidate) == plan['candidateSha']
    for name, path in [('v7',parent),('combined',candidate)]:
        # The original opening adapter calls a verbatim candidate entry point 'combined'.
        dest = scratch / name
        with ZipFile(path) as z:
            z.extractall(dest)
        subprocess.run(['bash',dest/'build.sh'],cwd=scratch,stdout=subprocess.DEVNULL,check=True)
    dest = scratch/'combined'
    baseline = scratch/'v7'
    digest = grid.engine.digest
    assert digest(dest/'bin/brain-black') == digest(baseline/'bin/brain') == package.BLACK_SHA
    assert digest(dest/'bin/brain-white') == package.WHITE_SHA
    python = ROOT / plan['modelPython']
    packed = base.scorer_env(dest,python)
    source = base.scorer_env(ROOT,python)
    source['FOW_PRIOR_MODEL'] = str(ROOT/plan['frozenExperiment']/'model')
    checks = {}
    for side in field.SIDES:
        reference = package.WHITE/'brain' if side=='white' else baseline/'bin/brain'
        env = dict(source)
        if side=='white':
            env.update(FOGITOS_EXACT_BELIEF='1', FOGITOS_PRICE_SIGHTING='1')
        assert base.check_scores('source',env,side,scratch)==base.check_scores('archive',packed,side,scratch)
        checks[side] = base.check_native(side,[(reference,ROOT/plan['stockfish'],env),
                                               (dest/'bin/brain',dest/'bin/stockfish14',packed)])
    field.save(out/'archive-checks.json',dict(candidate=plan['candidateSha'],v7=package.PARENT,
               white=package.WHITE_SHA,black=package.BLACK_SHA,fixedWork=checks))


def command(plan, spec, side, out, dest):
    return base.command(plan, dict(spec,arm='combined' if spec['arm']=='candidate' else 'v7'), side, out, dest)


def game(plan, dest):
    grid.ready(plan,dest)
    with patch.object(field,'command',command):
        field.play(plan,dest)
    row = field.read(dest/'audited.json')
    work = Counter()
    for side in field.SIDES:
        log = dest/(side+'.jsonl.gz')
        if not log.exists():
            assert row['forfeit']
            continue
        white_sighting = row['arm']=='candidate' and row['color']==side=='white'
        with gzip.open(log,'rt') as stream:
            for turn in map(json.loads,stream):
                if 'beliefSeconds' in turn:
                    assert bool(turn.get('combinedBelief')) == white_sighting
                if turn['decisionSource']!='search':
                    continue
                assert turn['tacticalEnabled'] and ('sightCalls' in turn)==white_sighting
                assert 'nightMode' not in turn
                if side==row['color']:
                    work['searches']+=1
                    for k in ('beliefSeconds','searchSeconds','iterations','sightCalls','sightDirected'):
                        work[k]+=turn.get(k,0)
    row['work']=dict(work)
    field.save(dest/'audited.json',row)
    if row['forfeit'] and (row['plies']==0 or 'startup' in row['reason'].lower()):
        field.save(ROOT/plan['output']/'startup-failures'/(row['id']+'.json'),row)


def compare(plan, rows, pairs):
    rng = random.Random(plan['bootstrapSeed'])
    values = {(r['arm'],r['seed'],r['color']):r['points'] for r in rows}
    seeds = sorted({r['seed'] for r in rows})
    assert len(values)==len(rows)==4*len(seeds)==400
    result = {}
    for seat in (*field.SIDES,'both'):
        if seat=='both':
            differences = [a-b for a,b in zip(pairs['candidate','v7'],pairs['v7','v7'])]
        else:
            differences = [values['candidate',s,seat]-values['v7',s,seat] for s in seeds]
        result[seat] = dict(change=statistics.mean(differences),paired95=base.ci(differences,rng))
    return result


def run(plan, path):
    if plan['opponents']!=['v7'] or plan['clock']!=[180,2]:
        raise ValueError('Unexpected clock or opponent')
    for name,digest in (plan['hashes']|plan['remoteHashes']).items():
        if grid.engine.digest(ROOT/name)!=digest:
            raise ValueError('Input changed: '+name)
    out = ROOT/plan['output']
    out.mkdir(exist_ok=False)
    field.save(out/'protocol.json',plan)
    setup(plan,out)
    lanes = base.setup_lanes(plan,out,path)
    (out/'slots').mkdir()
    (out/'slots'/'0').touch()
    (out/'startup-failures').mkdir()
    report=dict(candidateSha=plan['candidateSha'],ready=False)
    for stage in ('smoke','direct','repeat'):
        roster=list(base.specs(plan,stage))
        assert len(roster)==(4 if stage=='smoke' else 400)
        assert all(s['opponent']=='v7' and s['arm'] in ('candidate','v7') for s in roster)
        with patch.object(field.jobs,'__file__',__file__):
            rows=field.jobs.execute(plan,path,stage,roster,lanes)
        expected={s['id']:s for s in roster}
        assert len(expected)==len(rows)==len({r['id'] for r in rows})
        assert all(all(r[k]==v for k,v in expected[r['id']].items()) for r in rows)
        scores,pairs=base.scores(plan,rows)
        cand=scores['candidate-v7']
        clean=not any(s['forfeits'] for s in scores.values())
        summary=dict(scores=scores)
        if stage=='smoke':
            passed=clean and cand['work'].get('sightDirected',0)>0 and all(r['work'].get('searches') for r in rows)
        else:
            summary['matchedDifference']=compare(plan,rows,pairs)
            passed=clean and cand['points']>=120 and cand['score95'][0]>.5
        summary['passed']=bool(passed)
        report[stage]=summary
        field.save(out/(stage+'-summary.json'),summary)
        field.save(out/'progress.json',report)
        print(stage,{a:[r['points'],r['games']] for a,r in scores.items()},'passed',passed,flush=True)
        if not passed:
            report['stopped']=stage
            break
    field.save(out/'startup-audit.json',grid.audit_starts(sorted(out.glob('*/*/startup.jsonl')),1))
    assert grid.engine.digest(out/package.NAME)==plan['candidateSha']
    report['ready']=report.get('repeat',{}).get('passed',False)
    field.save(out/'result.json',report)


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
                raise RuntimeError('Repeated startup forfeits; hold admissions')
            game(plan,Path(sys.argv[2]))

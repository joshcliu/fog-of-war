"""Fresh, receipt-verified assessments of two frozen private-history models."""
from collections import defaultdict
import hashlib
import json
import os
from pathlib import Path
import random
import shutil
from statistics import mean
import sys

import numpy as np

from benchmarks.v7_alias_attack.local_check import compute_slot, scorer_env
from benchmarks.v7_committed_defender import study as commit
from benchmarks.v7_target_structure import king_forecast as king, verified_target_archive as trusted
from benchmarks.v7_target_structure import king_forecast_review


ROOT=trusted.ROOT
STUDIES={'king':king, 'commitment':commit}


def paths(mode):
    module=STUDIES[mode]
    name=module.ID.removesuffix('v1')+'v2'
    return module.PLAN.with_name(name+'.json'), ROOT/'results'/name


def register(mode):
    plan,_=paths(mode)
    old=STUDIES[mode]
    settings=json.loads(old.PLAN.read_bytes())
    assert not list(king.OUT.glob('*-sealed.json')) and not list(commit.OUT.glob('forecast-*.json'))
    splits=json.loads(king.PLAN.read_bytes())['splits']
    def families(paths):
        return {tuple(json.loads((ROOT/z).read_bytes())['opening'][:2]) for z in paths}
    train=families(splits['train'])
    previous=train | families(splits['validation']) | families(splits['test'])
    groups,pins=trusted.sources()
    for f in (old.PLAN,king.PLAN,Path(__file__).resolve(),Path(trusted.__file__).resolve(),
              Path(king_forecast_review.__file__).resolve(),old.OUT/'failure.json',
              ROOT/'dist/fogitos-v7-tactical32.zip'):
        pins[str(f.relative_to(ROOT))]=old.digest(f) if mode=='commitment' else king.archive.digest(f)
    pins=settings['pins'] | pins
    digest=king.archive.digest
    fresh=lambda f:hashlib.sha256((mode+'-verified-v2/'+' '.join(f)).encode()).digest()
    paired=sorted((f for f in groups if f not in train),key=lambda f:(f in previous,fresh(f)))
    common=dict(id=plan.stem,old=old.ID,repair='The original reader stopped on a display-label assertion before its first forecast. Bind both seats to exact normal-clock v7 launch arguments and the archive release ID, then canonicalize only seat display names in separate, verified copies. Original outputs remain sealed. All new assessment archive seeds come from five different panels than the failed runs. Original target and decision gates are frozen.')
    if mode=='king':
        keys=[f for f in paired if f not in previous]
        assert len(keys)==22
        cohort={name:[z for f in fam for z in groups[f]] for name,fam in
                [('validation',keys[:8]),('test',keys[8:])]}
        table=king.OUT/'transitions.npy'
        pins[str(table.relative_to(ROOT))]=digest(table)
        config=dict(**common,splits=cohort,bootstrap=3563700001,table=str(table.relative_to(ROOT)),
                    selection=settings['selection'],comparison=settings['comparison'],
                    design='Reuse the fitted transition matrix byte-for-byte. Eight validation and fourteen assessment opening families all outside every former split. Forecasts precede both moves. Grade archived decisions on one BLAS thread under the local compute lock. A pass earns a comparison with rooted v7 predictions and a separate intervention test.')
        inputs=[z for paths_ in cohort.values() for z in paths_]
    else:
        cases=[]
        # Both seats from one seeded game per family make the pair explicit.
        for i,f in enumerate(paired[:24]):
            rel=min(groups[f],key=lambda z:hashlib.sha256(('commit-v2/'+z).encode()).digest())
            spec=json.loads((ROOT/rel).read_bytes())
            for side in ('white','black'):
                cases.append(dict(archiveSeed=spec['seed'],seat=side,turn=(4,8,12,16)[i%4],
                                  family=' '.join(f),spec=rel))
        assert len(cases)==48
        for f in (commit.OUT/'brain',commit.OUT/'qualification.json'):
            pins[str(f.relative_to(ROOT))]=digest(f)
        config=dict(**common,cases=cases,seed=3564100001,bootstrap=3564300001,
                    rate=settings['rate'],gate=settings['gate'],
                    design='48 private forecasts across 24 families outside calibration. Both acting colors from the same archived game in each family. Prioritize families unused by either original assessment. Use the already parity-qualified binary, original 4-round forecast and original scoring. Every unsupported origin counts at zero gain. A pass earns a fresh color-balanced terminal screen.',
                    **{k:settings[k] for k in ('brain','engine','model')})
        inputs=[c['spec'] for c in cases]
    trusted.pin_inputs(pins,inputs)
    king.archive.write(plan,config|dict(pins=pins))


def run_king(config,manifest,out,plan):
    # The study module is imported into this isolated command-line process.
    # Its original grading and sealed prefix verifier read these output paths.
    king.OUT,king.PLAN=out,plan
    table=out/'transitions.npy'
    shutil.copyfile(ROOT/config['table'],table)
    trans=king.matrices(np.load(table))
    results={}
    for split in ('validation','test'):
        paths_=[manifest[z]['spec'] for z in config['splits'][split]]
        result=king.grade(king.save_predictions(paths_,trans,split),config['bootstrap'])
        m=result['metrics']
        qualifies=m['nll']['gain']>0 and m['destination']['gain']>0
        if split=='test':
            qualifies &= (result['kingSteps']>=100 and m['destination']['gain']>=.05
                          and m['destination']['interval'][0]>0 and m['top']['gain']>=0)
        results[split]=result
        if not qualifies:break
    king.archive.write(out/'result.json',dict(**results,qualifies=bool(qualifies and 'test' in results),
                      protocol=king.archive.digest(plan),table=king.archive.digest(table)))
    king_forecast_review.review()


def run_commitment(config,manifest,out,plan):
    binary=commit.OUT/'brain'
    proof=commit.OUT/'qualification.json'
    assert commit.digest(binary)==json.loads(proof.read_bytes())['binary']
    shutil.copy2(binary,out/'brain')
    shutil.copyfile(proof,out/'qualification.json')
    os.environ.update(scorer_env(ROOT,sys.executable),FOW_PRIOR_MODEL=str(ROOT/config['model']),
                      FOGITOS_COMMIT_REPLY='0',OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1')
    rows=[]
    for i,item in enumerate(config['cases']):
        case=item | {'path':str(Path(manifest[item['spec']]['spec']).with_name('replay.json.gz'))}
        obs=commit.forecast(config,binary,case,i)
        commit.write(out/f'forecast-{i}.json',dict(case=case,**obs))
        rows.append(dict(**case,status=obs['status'],**commit.grade(case,obs)))
        commit.write(out/f'grade-{i}.json',rows[-1])
    groups=defaultdict(list)
    for row in rows:groups[row['family']].append(row['gain'])
    assert len(groups)==24 and all(len(v)==2 for v in groups.values())
    diffs=[mean(v) for v in groups.values()]
    rng=random.Random(config['bootstrap'])
    boot=sorted(mean(rng.choices(diffs,k=len(diffs))) for _ in range(10000))
    def describe(group):
        ss=[r for r in group if r['status']=='supported']
        return dict(scheduled=len(group),supported=len(ss),changed=sum(r['changed'] for r in ss),
                    rawTop=sum(r['rawTop'] for r in ss),modelTop=sum(r['modelTop'] for r in ss),
                    rawNLL=mean(r['rawLoss'] for r in ss) if ss else None,
                    modelNLL=mean(r['modelLoss'] for r in ss) if ss else None)
    overall=describe(rows)
    commit.write(out/'result.json',dict(overall=overall,byActingSeat={s:describe([r for r in rows if r['seat']==s])
                 for s in ('white','black')},familyGain=mean(diffs),paired95=[boot[249],boot[9749]],
                 qualifies=overall['supported']>=32 and overall['changed']>=12 and mean(diffs)>=.05 and boot[249]>0,
                 protocol=commit.digest(plan),binary=commit.digest(binary)))


def run(mode):
    plan,out=paths(mode)
    config=json.loads(plan.read_bytes())
    assert all(king.archive.digest(ROOT/k)==v for k,v in config['pins'].items())
    out.mkdir(exist_ok=False)
    try:
        inputs=([z for cohort in config['splits'].values() for z in cohort] if mode=='king'
                else [r['spec'] for r in config['cases']])
        manifest=trusted.materialize(inputs,out/'inputs')
        if mode=='king':
            run_king(config,manifest,out,plan)
        else:
            run_commitment(config,manifest,out,plan)
    except BaseException as exc:
        king.archive.write(out/'failure.json',dict(error=repr(exc)))
        raise


if __name__=='__main__':
    mode,action=sys.argv[1:]
    if mode not in STUDIES:raise SystemExit('use king or commitment')
    if action=='register':register(mode)
    elif action=='run':
        with compute_slot(paths(mode)[0].stem):run(mode)
    else:raise SystemExit('use register or run')

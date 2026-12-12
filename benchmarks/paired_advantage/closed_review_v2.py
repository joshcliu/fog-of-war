"""Describe a closed failed study; no fits, selection changes, or game decisions.

Run under compute_slot.py. All cases are retained. The three replay examples
are deliberately outcome-selected explanations, never a strength estimate.
"""
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import numpy as np
import torch
from benchmarks.action_value.model import ActionValue, arrays
from benchmarks.paired_advantage.fit import predict


def read(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def weighted(rows):
    groups = Counter(r['group'] for r in rows)
    w = np.array([1 / (len(groups) * groups[r['group']]) for r in rows])
    assert abs(w.sum() - 1) < 1e-12
    return w


def correlation(a, b, w):
    x, y = a - w @ a, b - w @ b
    d = float(np.sqrt((w @ (x*x)) * (w @ (y*y))))
    return float(w @ (x*y)) / d if d else None


def summary(rows, p):
    p = np.asarray(p, dtype=np.float64)
    y = np.array([r['outcomes'] for r in rows], dtype=float)
    assert y.shape[:2] == p.shape == (len(rows), 2) and np.isfinite(y).all()
    w = weighted(rows); mean = y.mean(2); gap = mean[:, 1] - mean[:, 0]
    estimate = p[:, 1] - p[:, 0]; choices = (estimate > 0).astype(int)
    contrast = float(w @ ((estimate-gap)**2))
    center = float(w @ ((p.mean(1)-mean.mean(1))**2))
    residual = float(w @ ((y-mean[:, :, None])**2).mean((1, 2)))
    brier = float(w @ ((p[:, :, None]-y)**2).mean((1, 2)))
    assert abs(brier-center-contrast/4-residual) < 1e-12
    return dict(parents=len(rows), groups=len({r['group'] for r in rows}),
        brier=brier, centerMse=center, gapMse=contrast, zeroGapMse=float(w @ (gap*gap)),
        gapCorrelation=correlation(estimate, gap, w), repeatResidual=residual,
        predictedGapRms=float(np.sqrt(w @ (estimate*estimate))),
        observedGapRms=float(np.sqrt(w @ (gap*gap))),
        alternativeFraction=float(w @ choices),
        score=float(w @ mean[np.arange(len(rows)), choices]),
        originalScore=float(w @ mean[:, 0]), gain=float(w @ (choices*gap)))


def signal(rows, seed):
    y = np.array([r['outcomes'] for r in rows], dtype=float)
    assert y.shape == (len(rows), 2, 16) and np.isfinite(y).all()
    assert len({r['group'] for r in rows}) == len(rows)
    d = y[:, 1] - y[:, 0]; first=d[:, :8].mean(1); second=d[:, 8:].mean(1)
    product = first*second
    rng=np.random.default_rng(seed)
    boot=np.array([product[rng.integers(0, len(rows), len(rows))].mean() for _ in range(10000)])
    both=(first != 0) & (second != 0)
    return dict(parents=len(rows), repeats=16,
        nonzeroBothHalves=int(both.sum()), sameSignBothHalves=int(((first*second>0)&both).sum()),
        halfGapCorrelation=correlation(first, second, weighted(rows)),
        observedMeanSquaredGap=float((d.mean(1)**2).mean()),
        estimatedMeanGapNoiseVariance=float((d.var(1, ddof=1)/16).mean()),
        crossHalfSquaredEffectMean=float(product.mean()),
        crossHalfSquaredEffect95=np.quantile(boot, [.025, .975]).tolist(),
        firstHalfSelectSecondHalfGain=float(((first>0)*second).mean()),
        secondHalfSelectFirstHalfGain=float(((second>0)*first).mean()),
        futureOutcomeOracleIsNotDeployable=True)


def main():
    method_path=ROOT/'results/paired-advantage-closed-review-method-2026-11-12-v2.json'
    method=read(method_path);out=ROOT/method['output'];assert not out.exists()
    source=ROOT/method['source'];terminal=read(source/'terminal.json')
    assert not terminal['failed'] and terminal['provenancePassed']
    assert read(source/'prediction-review.json')['passed'] and not read(source/'evaluation.json')['passed']
    plan=read(source/'protocol.json');teacher=ROOT/plan['learning']['teacher']['checkpoint']
    assert sha(teacher)==plan['learning']['teacher']['sha256']
    files=[method_path, Path(__file__).resolve(), teacher,
        ROOT/'benchmarks/action_value/model.py', ROOT/'benchmarks/paired_advantage/fit.py']
    files += [source/n for n in ('terminal.json','prediction-review.json','protocol.json','evaluation.json','test-probabilities.npz')]
    rows={s:read(source/'data'/f'{s}.json') for s in ('train','test')}
    files += [source/'data'/f'{s}.json' for s in rows]
    models={}
    for arm in ('absolute','paired'):
        for seed in plan['learning']['seeds']:
            key=f'{arm}-{seed}';p=source/key/'result.json';fit=read(p);files.append(p)
            models[key]=dict(selected=fit['selected'], final=fit['epochs'][-1])
            for e in models[key].values():
                p=ROOT/e['checkpoint'];assert sha(p)==e['sha256'];files.append(p)
    pins={str(p.relative_to(ROOT)):sha(p) for p in set(files)}
    torch.set_num_threads(1);state=torch.load(teacher,map_location='cpu',weights_only=True)['state']
    xs={s:arrays([r['features'] for r in rr]) for s,rr in rows.items()}
    reports={};selected_predictions={}
    with np.load(source/'test-probabilities.npz',allow_pickle=False) as saved:
        for key,entries in models.items():
            reports[key]={}
            for name,e in entries.items():
                ck=torch.load(ROOT/e['checkpoint'],map_location='cpu',weights_only=True)
                assert key==f"{ck['arm']}-{ck['seed']}" and e['epoch']==ck['epoch']
                m=ActionValue('representation',state);m.load_state_dict(ck['state']);m.eval()
                metrics={};difference=None
                for s in rows:
                    p=predict(m,xs[s],'cpu');metrics[s]=summary(rows[s],p)
                    if s=='test' and name=='selected':
                        difference=float(np.abs(p-saved[key]).max());assert difference<2e-6
                        selected_predictions[key]=saved[key].copy()
                        actual=read(source/'evaluation.json')['metrics'][key]
                        assert abs(metrics[s]['score']-actual['scoreLower'])<1e-12
                reports[key][name]=dict(epoch=e['epoch'],metrics=metrics,savedPredictionMaxDifference=difference)
    test=rows['test'];means=np.array([r['outcomes'] for r in test]).mean(2)
    gaps=means[:,1]-means[:,0]
    both_alt=np.logical_and.reduce([selected_predictions[f'paired-{s}'][:,1]>selected_predictions[f'paired-{s}'][:,0] for s in plan['learning']['seeds']])
    both_original=np.logical_and.reduce([selected_predictions[f'paired-{s}'][:,1]<=selected_predictions[f'paired-{s}'][:,0] for s in plan['learning']['seeds']])
    rules=[('largest_common_adverse_override',both_alt,False),('largest_common_beneficial_override',both_alt,True),('largest_common_missed_opportunity',both_original,True)]
    examples=[]
    for label,mask,descending in rules:
        eligible=[i for i in range(len(test)) if mask[i]]
        if not eligible:continue
        i=sorted(eligible,key=lambda i:((-1 if descending else 1)*gaps[i],test[i]['index']))[0]
        r=test[i]
        examples.append(dict(reason=label,index=r['index'],sourceIndex=r['index']-768,
            private=r['features']['private'],actions=r['features']['actions'],search=r['features']['search'],
            outcomes=r['outcomes'],meanReturns=means[i].tolist(),gap=float(gaps[i]),
            predictions={k:v[i].tolist() for k,v in selected_predictions.items()}))
    assert all(sha(ROOT/p)==h for p,h in pins.items())
    result=dict(passed=True,posthoc=True,checkedAt=datetime.now(timezone.utc).isoformat(),
        inputHashes=pins,reports=reports,repeatSignal=signal(test,method['bootstrapSeed']),
        examples=examples,modelsTrained=False,selectionChanged=False,strengthEvidence=False)
    with out.open('x') as f:json.dump(result,f,indent=2,allow_nan=False);f.write('\n')
    print(json.dumps(dict(repeatSignal=result['repeatSignal'],
        selected={k:v['selected']['metrics'] for k,v in reports.items()},
        examples=[{k:r[k] for k in ('reason','index','sourceIndex','actions','meanReturns','gap')} for r in examples]),indent=2))


if __name__=='__main__':main()

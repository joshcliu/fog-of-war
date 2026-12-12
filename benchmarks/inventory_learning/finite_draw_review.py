"""Passive finite-sample Brier-bias audit of a completed development study.

No inference, new samples, model selection, or changes to original gates.
"""
import argparse
from datetime import datetime, timezone
import itertools
import json
from pathlib import Path
import signal
import sys
import time
import traceback

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
import numpy as np
from benchmarks.compute_slot import compute_slot
from benchmarks.inventory_learning.archive_review import read,sha,comparison


def save(path,value):
    with Path(path).open('x') as handle:
        json.dump(value,handle,indent=2,allow_nan=False);handle.write('\n')


def scores(counts,target):
    n=counts.sum(-1)
    assert np.issubdtype(counts.dtype,np.integer) and (counts>=0).all() and (n>1).all()
    probabilities=counts/n[:,None]
    plug=((probabilities-np.eye(counts.shape[1])[target])**2).sum(-1)
    bias=(1-(probabilities**2).sum(-1))/(n-1)
    unbiased=plug-bias
    # Separate factorial-moment formula, counting unequal draw pairs.
    target_count=counts[np.arange(len(target)),target]
    pairs=(counts*(counts-1)).sum(-1)/(n*(n-1))-2*target_count/n+1
    assert np.max(np.abs(unbiased-pairs))<1e-12
    assert (bias>=-1e-12).all() and (bias<=1/(n-1)+1e-12).all()
    return dict(plugin=plug,correction=bias,unbiased=unbiased)


def preflight():
    cases=0
    for p in (np.array([.2,.3,.5]),np.array([0.,.25,.75]),np.array([1.,0.,0.])):
        for n in (2,3):
            for y in range(3):
                expected=0.
                for values in itertools.product(range(3),repeat=n):
                    c=np.bincount(values,minlength=3)[None]
                    expected+=float(np.prod(p[list(values)]))*scores(c,np.array([y]))['unbiased'][0]
                exact=float(((p-np.eye(3)[y])**2).sum())
                assert abs(expected-exact)<1e-12
                cases+=1
    return dict(exhaustiveCases=cases,unbiasedExpectationExact=True)


def run(plan,out):
    save(out/'preflight.json',preflight())
    closed=read(ROOT/plan['closedStatus'])
    assert closed['processPresent'] is False and closed['state']['status']=='completed'
    index=read(ROOT/plan['dataIndex'])
    games={r['id']:r for r in index['games'] if r['split']=='development'}
    results={};summaries={};contexts=positions=0
    for spec in plan['models']:
        folder=ROOT/spec['folder'];saved=read(folder/'development-samples.json');rows=[]
        assert [r['id'] for r in saved]==list(games)
        with np.load(folder/'draws.npz',allow_pickle=False) as draws:
            for game in saved:
                sides=[]
                for side in game['streams']:
                    stream=next(s for s in games[game['id']]['streams'] if s['side']==side['side'])
                    examples=[]
                    with np.load(ROOT/stream['path'],allow_pickle=False) as data:
                        for e in side['examples']:
                            target=data['targets'][e['index']]
                            assert int(data['decisions'][e['index']])==e['ply']
                            hidden=~data['features'][e['ply'],12].reshape(64)
                            tokens=draws[e['rawKey']]
                            histogram=(tokens[:,:,None]==np.arange(7)[None,None]).sum(0)
                            assert len(tokens)==e['proposalCount']==64
                            assert np.array_equal(histogram,np.asarray(e['histogram']))
                            values=scores(histogram,target)
                            example={}
                            for field,mask in (('all',hidden),('occupied',hidden&(target>0))):
                                for key,value in values.items():
                                    example[key+'_'+field]=float(value[mask].mean()) if mask.any() else None
                                old=e['values'][field];new=example['plugin_'+field]
                                assert (old is None and new is None) or abs(old-new)<1e-12
                            examples.append(example);contexts+=1;positions+=len(tokens)
                    side_values={}
                    for field in ('all','occupied'):
                        for method in ('plugin','correction','unbiased'):
                            key=method+'_'+field;v=[e[key] for e in examples if e[key] is not None]
                            side_values[key]=float(np.mean(v)) if v else None
                    sides.append(side_values)
                aggregate={}
                for field in ('all','occupied'):
                    for method in ('plugin','correction','unbiased'):
                        key=method+'_'+field;v=[s[key] for s in sides if s[key] is not None]
                        aggregate[key]=float(np.mean(v)) if v else None
                    old=game['values'][field];new=aggregate['plugin_'+field]
                    assert (old is None and new is None) or abs(old-new)<1e-12
                rows.append(dict(id=game['id'],group=game['group'],values=aggregate))
        results[spec['name']]=rows
        summaries[spec['name']]={k:float(np.mean([r['values'][k] for r in rows if r['values'][k] is not None]))
                                for k in rows[0]['values']}
        save(out/(spec['name']+'.json'),rows)
    comparisons={}
    for seed in plan['modelSeeds']:
        raw=results[f'raw-{seed}'];budget=results[f'budget-{seed}']
        comparisons[str(seed)]={field:comparison(budget,raw,field,plan['bootstrapSeed'],plan['bootstrapDraws'])
           for field in ('plugin_all','plugin_occupied','unbiased_all','unbiased_occupied')}
    return dict(passed=True,summaries=summaries,comparisons=comparisons,modelContexts=contexts,
       archivedDrawsChecked=positions,savedHistogramAndOriginalScoreParity=True,
       originalGatesUnchanged=True,postHocDevelopmentDiagnostic=True,newSamples=0,modelSelection=False,
       strengthEvidence=False)


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);a=p.parse_args()
    plan=read(a.plan);out=ROOT/plan['output'];out.mkdir(exist_ok=False);started=time.monotonic()
    def timeout(*_):raise TimeoutError('Finite draw audit wall limit')
    signal.signal(signal.SIGALRM,timeout);signal.alarm(plan['wallSeconds'])
    try:
        with compute_slot(plan['id']):
            for name,digest in plan['hashes'].items():assert sha(ROOT/name)==digest,name
            save(out/'protocol.json',plan)
            result=run(plan,out)
            for name,digest in plan['hashes'].items():assert sha(ROOT/name)==digest,name
            result.update(checkedAt=datetime.now(timezone.utc).isoformat(),seconds=time.monotonic()-started,sourcePins=len(plan['hashes']))
            save(out/'review.json',result);print(json.dumps(result,indent=2))
    except BaseException as exc:
        save(out/'failure.json',dict(error=repr(exc),traceback=traceback.format_exc(),seconds=time.monotonic()-started));raise


if __name__=='__main__':main()

"""Closed-artifact review with independent group metrics and gate arithmetic."""
import argparse, json, os, sys
from collections import defaultdict
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0,str(ROOT))
import numpy as np
import torch
from benchmarks.compute_slot import compute_slot
from benchmarks.public_policy.learning_data import read, save, sha, arrays, identifier
from research.short_context_policy import model


def grouped(rows, values):
    bucket = defaultdict(lambda:defaultdict(list))
    for row, value in zip(rows, values): bucket[row['metadata']['group']][row['metadata']['side']].append(float(value))
    return {g:float(np.mean([np.mean(v) for v in sides.values()])) for g,sides in bucket.items()}


def metrics(rows, probs):
    nll = []; top3 = []
    for row,p in zip(rows,probs):
        legal = row['features']['legal']; p = p[:len(legal)]
        assert np.isfinite(p).all() and min(p)>0 and abs(p.sum()-1)<2e-6
        i = legal.index(row['target']); nll.append(-np.log(float(p[i])))
        top3.append(i in sorted(range(len(p)), key=lambda k:(-float(p[k]),k))[:3])
    return np.array(nll), np.array(top3,dtype=float)


def review(plan):
    out = ROOT/plan['studyOutput']; source = read(ROOT/plan['studyPlan'])
    assert read(out/'terminal.json')['completed'] and not (out/'failure.json').exists()
    for name,digest in plan['hashes'].items(): assert sha(ROOT/name)==digest,name
    assert read(out/'inputs-before.json') == read(out/'inputs-after.json') == source['hashes']
    for name,digest in source['hashes'].items(): assert sha(ROOT/name)==digest,name
    datasets = {s:read(out/'data'/f'{s}.json') for s in ('train','validation','test')}
    groups = {s:{r['metadata']['group'] for r in rows} for s,rows in datasets.items()}
    for a,b in [('train','validation'),('train','test'),('validation','test')]: assert not groups[a]&groups[b]
    assert {k:len(v) for k,v in groups.items()} == source['splitGames']
    selection = read(out/'selection.json'); selected = {g['id']:g for g in selection['selected']}
    assert len(selected)==sum(source['splitGames'].values())
    for s,rows in datasets.items():
        for row in rows:
            item = selected[row['metadata']['game']]
            assert item['family']==row['metadata']['group'] and item['split']==s
    collected = read(out/'collection.json'); exported = {}
    for item in collected:
        assert sha(ROOT/item['path'])==item['sha256']
        assert all(x['hiddenFieldInvariant'] and len(x['rejected'])==5 for x in item['privacy'])
        for row in read(ROOT/item['path']):
            key=identifier(row); assert key not in exported; exported[key]=row
    assert {identifier(r):r for rows in datasets.values() for r in rows}==exported
    assert read(out/'contracts.json')['passed']
    fits = read(out/'fits.json'); locked=read(out/'selected-before-test.json')
    assert len(fits)==8
    for fit in fits:
        assert fit['testPredictions']==0 and len(fit['epochs'])==source['epochs']
        assert all(Path(p).name in ('train.json','validation.json') for p in fit['openedDataFiles'])
        for epoch in fit['epochs']: assert sha(ROOT/epoch['checkpoint'])==epoch['sha256']
        chosen=min(fit['epochs'],key=lambda e:(e['validationNll'],e['epoch']))
        assert chosen==fit['selected']==locked[f"{fit['arm']}-{fit['seed']}"]
    rows=datasets['test']; assert read(out/'test-ids.json')==[identifier(r) for r in rows]
    probs=np.load(out/'test-probabilities.npz'); gate=read(out/'gate.json'); recomputed={}; predictionChecks=0
    with torch.no_grad():
        for key,item in locked.items():
            state=torch.load(ROOT/item['checkpoint'],map_location='cpu',weights_only=True)
            net=model(state['arm']);net.load_state_dict(state['state']);net.eval()
            actual=net(*arrays(rows[:16])).numpy()
            expected=probs[key][:16,:actual.shape[1]]
            # Predeclared cross-platform float32 tolerance for deeper network.
            # Scientific scores are checked independently against sealed arrays.
            assert np.allclose(actual,expected,atol=1e-4,rtol=0)
            assert np.abs(actual-expected).sum(1).max()<=1e-3
            assert np.array_equal(actual.argmax(1),expected.argmax(1))
            predictionChecks+=len(actual)
    def compare(a,b,reference,kind):
        ca,cb=metrics(rows,probs[a]),metrics(rows,probs[b]);checks=[]
        for name,indices in [('all',list(range(len(rows)))),('postOpening',[i for i,r in enumerate(rows) if r['features']['ply']>=24])]:
            sub=[rows[i] for i in indices];ga=grouped(sub,ca[0][indices]);gb=grouped(sub,cb[0][indices]);keys=sorted(ga)
            nll=float(np.mean(list(ga.values())));base=float(np.mean(list(gb.values())))
            top3=float(np.mean(list(grouped(sub,ca[1][indices]).values())));control3=float(np.mean(list(grouped(sub,cb[1][indices]).values())))
            uniform=float(np.mean(list(grouped(sub,[np.log(len(r['features']['legal'])) for r in sub]).values())))
            delta=np.array([ga[k]-gb[k] for k in keys]);rng=np.random.default_rng(source['bootstrapSeed'])
            ix=rng.integers(0,len(keys),(10000,len(keys)))
            record=reference['slices'][name]
            if kind=='clock':
                interval=np.percentile(delta[ix].mean(1),[2.5,97.5]).tolist()
                for k,v in dict(nll=nll,controlNll=base,top3=top3,controlTop3=control3,uniformNll=uniform).items():assert abs(record[k]-v)<1e-10
                assert np.allclose(record['paired95NllDifference'],interval,atol=1e-10)
                checks.append((interval[1]<=.03*base and top3>=control3-.02,top3>=.60 and nll<=.8*uniform))
            else:
                gain=float(-delta.mean()/base);interval=np.percentile(-delta[ix].mean(1),[2.5,97.5]).tolist()
                assert abs(record['relativeNllGain']-gain)<1e-10 and np.allclose(record['paired95Gain'],interval,atol=1e-10)
                checks.append(gain>=.05 and interval[0]>0)
        return (all(x[0] for x in checks),all(x[1] for x in checks)) if kind=='clock' else all(checks)
    clock={};gain={}
    for seed in source['modelSeeds']:
        for architecture in ('small','attention'):
            key=f'{architecture}-{seed}';clock[key]=compare(f'{architecture}-short-{seed}',f'{architecture}-clock-{seed}',gate['clockComparisons'][key],'clock')
        for suffix in ('clock','short'):
            key=f'{suffix}-{seed}';gain[key]=compare(f'attention-{suffix}-{seed}',f'small-{suffix}-{seed}',gate['architectureComparisons'][key],'architecture')
    ni=all(clock[f'attention-{s}'][0] for s in source['modelSeeds']);competence=all(clock[f'attention-{s}'][1] for s in source['modelSeeds'])
    architecture=all(gain[f'short-{s}'] for s in source['modelSeeds']);times=read(out/'latencies.json')
    fast=all(float(np.percentile(times[f'attention-short-{s}']['singleMilliseconds'],95))<=10 and float(np.percentile(times[f'attention-short-{s}']['batch32Milliseconds'],95))<=50 for s in source['modelSeeds'])
    assert (ni,competence,architecture,fast,ni and competence and architecture and fast)==(gate['noninferiorityGate'],gate['competenceGate'],gate['architectureGate'],gate['latencyGate'],gate['offlineGate'])
    assert gate['playingGames']==0 and not gate['strengthQualified'] and gate['lockedCandidate']=='attention-short'
    return dict(passed=True,sourcePins=len(source['hashes']),artifactPins=len(plan['hashes']),exportedRows=len(exported),
                testRows=len(rows),testGroups=len(groups['test']),checkpointsChecked=sum(len(f['epochs']) for f in fits),
                predictionRowsChecked=predictionChecks,clockComparisons=clock,architectureComparisons=gain,
                offlineGate=gate['offlineGate'],playingGames=0)


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);a=p.parse_args();plan=read(a.plan)
    with compute_slot(plan['id']):
        torch.set_num_threads(1);torch.set_num_interop_threads(1)
        output=ROOT/plan['output'];output.mkdir(exist_ok=False)
        try:save(output/'review.json',review(plan))
        except BaseException as error:save(output/'failure.json',dict(error=repr(error)));raise


if __name__=='__main__':main()

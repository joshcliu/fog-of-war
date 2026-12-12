"""Recalculate saved outcomes/selection independently and replay selected weights."""
import argparse
from collections import defaultdict
import math
from pathlib import Path
import random
import sys

ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
import numpy as np
import torch
from benchmarks.public_policy.learning_data import read,save,sha

def close(a,b):assert np.allclose(a,b,atol=2e-7,rtol=2e-6),(a,b)
def grouped(rows,values):
    assert len(rows)==len(values);d=defaultdict(list)
    for r,v in zip(rows,values):assert math.isfinite(float(v));d[r['group']].append(float(v))
    return [sum(d[k])/len(d[k]) for k in sorted(d)]
def mean(rows,values):
    g=grouped(rows,values);return sum(g)/len(g)
def bootstrap(rows,values,seed):
    v=grouped(rows,values);rng=random.Random(seed)
    draws=sorted(sum(rng.choices(v,k=len(v)))/len(v) for _ in range(10000))
    return [sum(v)/len(v),draws[249],draws[9749]]
def bounds(rows,p):
    assert p.shape==(len(rows),2) and np.isfinite(p).all() and (p>=0).all() and (p<=1).all()
    answer=[]
    for r,pr in zip(rows,p):
        lo=hi=0.
        for action in (0,1):
            for y in r['outcomes'][action]:
                q=float(pr[action])
                if y is None:hi+=max(q*q,(1-q)*(1-q))
                else:lo+=(q-y)*(q-y);hi+=(q-y)*(q-y)
        answer.append((lo/(2*len(r['outcomes'][0])),hi/(2*len(r['outcomes'][0]))))
    return answer
def chosen(p):return [1 if float(x[1])>float(x[0]) else 0 for x in p]
def gain(rows,a,b):
    v=[]
    for r,x,y in zip(rows,a,b):
        if x==y:v.append(0.);continue
        v.append(sum((0 if u is None else u)-(1 if w is None else w)
            for u,w in zip(r['outcomes'][x],r['outcomes'][y]))/len(r['outcomes'][x]))
    return v
def policy(rows,choices):
    lower=[];upper=[]
    for row,a in zip(rows,choices):
        ys=row['outcomes'][a];s=sum(x for x in ys if x is not None)
        lower.append(s/len(ys));upper.append((s+sum(x is None for x in ys))/len(ys))
    return [mean(rows,lower),mean(rows,upper),mean(rows,choices)]

def gap_errors(rows,predictions):
    answer=[]
    for row,p in zip(rows,predictions):
        bounds=[]
        for ys in row['outcomes']:
            assert ys and all(y is None or y in (0.,.5,1.) for y in ys)
            total=sum(y for y in ys if y is not None)
            bounds.append((total/len(ys),(total+sum(y is None for y in ys))/len(ys)))
        low=bounds[1][0]-bounds[0][1];high=bounds[1][1]-bounds[0][0]
        gap=float(p[1])-float(p[0]);distance=max(low-gap,0.,gap-high)
        answer.append((distance*distance,max((gap-low)**2,(gap-high)**2)))
    return answer

def audit(plan,out):
    assert read(out/'protocol.json')==plan and read(out/'data-review.json')['trainingAdmitted']
    data={s:read(out/'data'/f'{s}.json') for s in ('train','validation','test')}
    review=read(out/'data-review.json');groups={};indices=set()
    for s,rows in data.items():
        assert sha(out/'data'/f'{s}.json')==review['files'][s]
        groups[s]={r['group'] for r in rows};assert len(rows)==review['counts'][s]['parents']
        assert len(groups[s])==review['counts'][s]['groups']
        for row in rows:
            assert set(row)=={'index','group','features','outcomes'} and row['index'] not in indices
            indices.add(row['index'])
    assert not groups['train']&groups['validation'] and not groups['train']&groups['test'] and not groups['validation']&groups['test']
    selected=read(out/'selected-before-test.json');keys={f'{a}-{s}' for a in ('absolute','paired') for s in plan['learning']['seeds']}
    assert set(selected)==keys;checkpoints=0
    for key in sorted(keys):
        fit=read(out/key/'result.json');assert fit['testPredictions']==0
        assert len(fit['epochs'])==plan['learning']['epochs']==100 and read(out/key/'execution.json')['ok']
        assert fit['openedDataFiles']=={str((out/'data'/n).relative_to(ROOT)):sha(out/'data'/n) for n in ('train.json','validation.json')}
        with np.load(out/key/'validation-probabilities.npz',allow_pickle=False) as p:pred=p['predictions']
        assert pred.shape==(100,len(data['validation']),2)
        for i,e in enumerate(fit['epochs']):
            assert e['epoch']==i+1 and sha(ROOT/e['checkpoint'])==e['sha256'];checkpoints+=1
            b=bounds(data['validation'],pred[i]);lo=mean(data['validation'],[x[0] for x in b]);hi=mean(data['validation'],[x[1] for x in b])
            close([lo,hi],[e['validation']['brierLower'],e['validation']['brierUpper']])
            ge=gap_errors(data['validation'],pred[i]);close([mean(data['validation'],[v[0] for v in ge]),mean(data['validation'],[v[1] for v in ge])],[e['validation']['gapMseLower'],e['validation']['gapMseUpper']])
        expected=min(fit['epochs'],key=lambda e:(e['validation']['gapMseUpper' if key.startswith('paired-') else 'brierUpper'],e['epoch']))
        assert fit['selected']==selected[key]==expected
    rows=data['test'];assert read(out/'test-parent-ids.json')==[r['index'] for r in rows]
    with np.load(out/'test-probabilities.npz',allow_pickle=False) as p:preds={k:p[k] for k in p.files}
    assert set(preds)==keys;report=read(out/'evaluation.json');errors={}
    for key,p in preds.items():
        b=bounds(rows,p);errors[key]=gap_errors(rows,p);m=report['metrics'][key]
        close([mean(rows,[v[0] for v in errors[key]]),mean(rows,[v[1] for v in errors[key]])],[m['gapMseLower'],m['gapMseUpper']])
        close([mean(rows,[v[0] for v in b]),mean(rows,[v[1] for v in b])],[m['brierLower'],m['brierUpper']])
        close(policy(rows,chosen(p)),[m['scoreLower'],m['scoreUpper'],m['alternativeFraction']])
        assert m['parents']==len(rows) and m['groups']==len(groups['test'])
    passes=[]
    for seed in plan['learning']['seeds']:
        key=f'paired-{seed}';base=f'absolute-{seed}';got=report['comparisons'][str(seed)]
        delta=[y[0]-x[1] for x,y in zip(errors[key],errors[base])]
        b=bootstrap(rows,delta,plan['learning']['bootstrapSeed'])
        g=bootstrap(rows,gain(rows,chosen(preds[key]),[0]*len(rows)),plan['learning']['bootstrapSeed'])
        over=bootstrap(rows,gain(rows,chosen(preds[key]),chosen(preds[base])),plan['learning']['bootstrapSeed'])
        close(b,[got['gapErrorImprovement'][v] for v in ('mean','lower','upper')])
        close(g,[got['gainOverOriginal'][v] for v in ('mean','lower','upper')])
        close(over,[got['gainOverAbsolute'][v] for v in ('mean','lower','upper')])
        passed=(report['metrics'][key]['gapMseUpper']<=plan['learning']['requiredGapMseRatio']*report['metrics'][base]['gapMseLower']
            and b[1]>0 and g[0]>=plan['learning']['requiredScoreGain'] and g[1]>0
            and over[0]>=plan['learning']['requiredGainOverAbsolute'] and over[1]>0)
        assert got['passed']==passed;passes.append(passed)
    raw=report['rawPolicies']
    for name,choice in [('original',[0]*len(rows)),('historicalValue',[int(r['features']['search'][1][0]>r['features']['search'][0][0]) for r in rows])]:
        close(policy(rows,choice),[raw[name][k] for k in ('lower','upper','alternativeFraction')])
    latency_ok=True;slowest=sorted(rows,key=lambda r:(-len(r['features']['private']['legal']),r['index']))[:32]
    assert set(report['latencies'])=={f'paired-{s}' for s in plan['learning']['seeds']}
    for r in report['latencies'].values():
        assert r['parentIds']==[x['index'] for x in slowest] and len(r['singleMilliseconds'])==320 and len(r['batch32Milliseconds'])==100
        assert all(math.isfinite(t) and t>=0 for t in r['singleMilliseconds']+r['batch32Milliseconds'])
        x,y=np.percentile(r['singleMilliseconds'],95),np.percentile(r['batch32Milliseconds'],95)
        close([x,y],[r['singleP95'],r['batch32P95']]);latency_ok &= x<=10 and y<=50
    assert report['latencyPassed']==bool(latency_ok) and report['passed']==bool(all(passes) and latency_ok)
    from benchmarks.action_value.model import arrays,ActionValue
    torch.set_num_threads(1);teacher=plan['learning']['teacher'];assert sha(ROOT/teacher['checkpoint'])==teacher['sha256']
    state=torch.load(ROOT/teacher['checkpoint'],map_location='cpu',weights_only=True)['state'];x=arrays([r['features'] for r in rows])
    with torch.no_grad():
        for key,e in selected.items():
            checkpoint=torch.load(ROOT/e['checkpoint'],map_location='cpu',weights_only=True)
            arm=checkpoint['arm'];assert key==f"{arm}-{checkpoint['seed']}" and checkpoint['epoch']==e['epoch']
            model=ActionValue('representation',state);model.load_state_dict(checkpoint['state']);model.eval()
            assert all(torch.equal(v,state[k]) for k,v in model.teacher.state_dict().items())
            actual=torch.cat([model(*(v[i:i+64] for v in x)).sigmoid() for i in range(0,len(rows),64)]).numpy()
            close(actual,preds[key])
    return dict(passed=True,checkpoints=checkpoints,selectedWeightReplays=4,allGroupsDisjoint=True,
        gatesPassed=report['passed'],latencyPassed=bool(latency_ok),testParents=len(rows),strengthEvidence=False)

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--plan',type=Path,required=True);ap.add_argument('--output',type=Path,required=True)
    a=ap.parse_args();plan=read(a.plan);result=audit(plan,ROOT/plan['output']);save(a.output,result);print(result)

if __name__=='__main__':main()

"""Independent saved-prediction/selection audit, with optional weight replay."""
import argparse
from collections import defaultdict
import json
import math
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
import numpy as np
from benchmarks.public_policy.learning_data import read,save,sha,identifier


def grouped(rows, values):
    buckets={}
    for row,value in zip(rows,values):
        m=row['metadata'];buckets.setdefault(m['group'],{}).setdefault(m['game'],{}).setdefault(m['side'],[]).append(float(value))
    return {g:sum(sum(sum(v)/len(v) for v in actors.values())/len(actors) for actors in games.values())/len(games)
            for g,games in buckets.items()}


def average(rows, values):
    vals=list(grouped(rows,values).values());return sum(vals)/len(vals)


def close(a,b):assert np.allclose(a,b,atol=2e-7,rtol=2e-6),(a,b)


def audit(plan, out, replay_weights=False):
    inputs=read(out/'inputs-before.json');assert all(inputs[n]==h for n,h in {**plan['hashes'],**plan['remoteHashes']}.items())
    assert read(out/'protocol.json')==plan
    data={s:read(out/'data'/(s+'.json')) for s in ('train','validation','test')}
    review=read(ROOT/plan['foundationReview']);original={}
    for path,digest in review['exportHashes'].items():
        assert sha(ROOT/path)==digest
        for line in (ROOT/path).read_text().splitlines():
            r=json.loads(line);original[identifier(r)]=r
    seen=set();splits={}
    for split,rows in data.items():
        assert len(rows)==review['splitRows'][split]
        for row in rows:
            key=identifier(row);assert key not in seen and original[key]==row and row['metadata']['split']==split;seen.add(key)
        splits[split]={r['metadata']['group'] for r in rows};assert len(splits[split])==review['splitGroups'][split]
    assert seen==original.keys() and not splits['train']&splits['test'] and not splits['validation']&splits['test'] and not splits['train']&splits['validation']
    selection=read(out/'selected-before-test.json');checks=0
    for arm in ('linear','current','memory'):
        for seed in plan['seeds']:
            key=f'{arm}-{seed}';folder=out/key;fit=read(folder/'result.json')
            assert fit['testPredictions']==0 and len(fit['epochs'])==40
            targets=read(folder/'validation-target-probabilities.json')
            assert targets['ids']==[identifier(r) for r in data['validation']]
            assert len(targets['probabilities'])==40
            recalculated=[]
            for e,probs in zip(fit['epochs'],targets['probabilities']):
                assert len(probs)==len(data['validation']) and all(math.isfinite(p) and 0<p<=1 for p in probs)
                loss=average(data['validation'],[-math.log(p) for p in probs]);close(loss,e['validationNll'])
                assert sha(ROOT/e['checkpoint'])==e['sha256'];checks+=1;recalculated.append((loss,e['epoch']))
            selected=fit['selected'];assert (selected['validationNll'],selected['epoch'])==min((e['validationNll'],e['epoch']) for e in fit['epochs'])
            assert selection['checkpoints'][key]==selected
            assert fit['openedDataFiles']=={str((out/'data'/n).relative_to(ROOT)):sha(out/'data'/n) for n in ('train.json','validation.json')}
            assert read(folder/'execution.json')['ok']
    gains=[1-selection['checkpoints'][f'memory-{s}']['validationNll']/selection['checkpoints'][f'current-{s}']['validationNll'] for s in plan['seeds']]
    close(gains,selection['memoryValidationGains']);locked='memory' if min(gains)>=.05 else 'current';assert selection['lockedArm']==locked
    rows=data['test'];assert read(out/'test-ids.json')==[identifier(r) for r in rows]
    report=read(out/'evaluation.json');assert report['lockedArm']==locked and report['testProbabilitiesSha256']==sha(out/'test-probabilities.npz')
    probabilities=dict(np.load(out/'test-probabilities.npz',allow_pickle=False));assert set(probabilities)==set(selection['checkpoints'])
    scores={}
    for key,matrix in probabilities.items():
        assert len(matrix)==len(rows);values={'nll':[],'top1':[],'top3':[]}
        for row,padded in zip(rows,matrix):
            legal=row['features']['legal'];p=padded[:len(legal)]
            assert (padded[len(legal):]==0).all() and np.isfinite(p).all() and (p>=.1/len(legal)-1e-7).all()
            close(p.sum(),1);target=legal.index(row['target']);order=sorted(range(len(legal)),key=lambda i:(-float(p[i]),i))
            values['nll'].append(-math.log(float(p[target])));values['top1'].append(float(order[0]==target));values['top3'].append(float(target in order[:3]))
        scores[key]=values
        for field in values:close(average(rows,values[field]),report['metrics'][key][field])
        assert set(grouped(rows,values['nll']))==set(report['metrics'][key]['groupNll'])
        for g,v in grouped(rows,values['nll']).items():close(v,report['metrics'][key]['groupNll'][g])
    passes={}
    for arm in ('current','memory'):
        for seed in plan['seeds']:
            key=f'{arm}-{seed}';got=report['comparisons'][key];network=scores[key];base=scores[f'linear-{seed}'];passed=True
            for name,indices in [('overall',list(range(len(rows)))),('postOpening',[i for i,r in enumerate(rows) if r['features']['ply']>=24])]:
                sub=[rows[i] for i in indices];n=grouped(sub,[network['nll'][i] for i in indices]);b=grouped(sub,[base['nll'][i] for i in indices])
                groups=sorted(n);gain=np.array([b[g]-n[g] for g in groups]);relative=float(gain.mean()/np.mean(list(b.values())))
                sample=np.random.default_rng(plan['bootstrapSeed']).integers(0,len(groups),(10000,len(groups)))
                interval=np.percentile(gain[sample].mean(axis=1),[2.5,97.5]);top3=average(sub,[network['top3'][i] for i in indices])
                close([relative,top3],[got[name]['relativeGain'],got[name]['top3']]);close(interval,got[name]['paired95Gain'])
                passed &= relative>=.05 and interval[0]>0 and top3>=.6
            uniform=average(rows,[math.log(len(r['features']['legal'])) for r in rows]);ug=1-average(rows,network['nll'])/uniform
            close(ug,got['relativeUniformGain']);passed &= ug>=.2
            expected_slices={}
            for field in ('side','teacher','phase'):
                labels=[('early' if r['features']['ply']<24 else 'middle' if r['features']['ply']<80 else 'late') if field=='phase' else r['metadata'][field] for r in rows]
                for value in set(labels):expected_slices[(field,value)]=[i for i,x in enumerate(labels) if x==value]
            assert {(s['field'],s['value']) for s in got['subgroups']}==set(expected_slices)
            for sub in got['subgroups']:
                ix=expected_slices[(sub['field'],sub['value'])];sr=[rows[i] for i in ix];groups=len({r['metadata']['group'] for r in sr})
                difference=average(sr,[network['nll'][i]-base['nll'][i] for i in ix])
                close(difference,sub['nllRegression']);assert groups==sub['groups'] and sub['formallyTested']==(groups>=12)
                if groups>=12:passed &= difference<=.1
            assert bool(passed)==got['passed'];passes[key]=bool(passed)
    latency_ok=True
    assert set(report['latencies'])=={f'{locked}-{s}' for s in plan['seeds']}
    chosen=sorted(rows,key=lambda r:(-len(r['features']['legal']),identifier(r)))[:32]
    for latency in report['latencies'].values():
        assert latency['ids']==[identifier(r) for r in chosen] and len(latency['singleMilliseconds'])==320 and len(latency['batch32Milliseconds'])==100
        a,b=np.percentile(latency['singleMilliseconds'],95),np.percentile(latency['batch32Milliseconds'],95)
        close([a,b],[latency['singleP95'],latency['batch32P95']]);latency_ok &= a<=10 and b<=50
    prediction_ok=all(passes[f'{locked}-{s}'] for s in plan['seeds'])
    assert report['predictionPassed']==prediction_ok and report['latencyPassed']==bool(latency_ok) and report['gatesPassed']==bool(prediction_ok and latency_ok)
    replayed=0
    if replay_weights:
        import torch
        from benchmarks.public_policy.learning_data import arrays
        from benchmarks.public_policy.learning_model import Policy
        torch.set_num_threads(1);inputs=arrays(rows)
        with torch.no_grad():
            for key,checkpoint in selection['checkpoints'].items():
                state=torch.load(ROOT/checkpoint['checkpoint'],map_location='cpu',weights_only=True);model=Policy(state['arm']);model.load_state_dict(state['state']);model.eval()
                actual=[]
                for start in range(0,len(rows),128):actual.append(model(*(x[start:start+128] for x in inputs)).numpy())
                assert np.allclose(np.concatenate(actual),probabilities[key],rtol=1e-5,atol=2e-6);replayed+=1
    return dict(passed=True,checkpoints=checks,models=len(probabilities),lockedArm=locked,
                teacherRows=len(original),testRows=len(rows),groups={s:len(g) for s,g in splits.items()},
                predictionPassed=prediction_ok,latencyPassed=bool(latency_ok),weightReplays=replayed,
                gatesPassed=bool(prediction_ok and latency_ok),strengthEvidence=False)


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--replay-weights',action='store_true');args=p.parse_args();plan=read(args.plan)
    save(args.output,audit(plan,ROOT/plan['output'],args.replay_weights))


if __name__=='__main__':main()

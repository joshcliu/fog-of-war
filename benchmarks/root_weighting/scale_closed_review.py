"""Closed scale-study audit with independent probability and cluster arithmetic."""
import argparse
from collections import defaultdict
from datetime import datetime,timezone
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
import numpy as np
import torch
from benchmarks.compute_slot import compute_slot
from benchmarks.root_weighting.marginal_fit_v2 import read,save,sha,setup
from research.selfplay.root_marginal_v2 import RootMarginalScorer

FIELDS=('hiddenBrier','occupiedBrier','emptyBrier','presentPlacementNll')
ARMS=('uniform','structure','raw','marginal')


def interval(delta,seed):
    indices=np.random.default_rng(seed).integers(0,len(delta),(10000,len(delta)))
    counts=np.stack([np.bincount(x,minlength=len(delta)) for x in indices])
    return np.quantile(np.einsum('ij,j->i',counts,delta,optimize=False)/len(delta),[.025,.975])


def audit(plan):
    spec=read(ROOT/plan['studyProtocol']);out=ROOT/spec['output'];status=read(ROOT/plan['closedStatus'])
    assert status['state']['id']==spec['id'] and status['state']['status']=='completed' and status['state']['exitCode']==0
    assert status['processPresent'] is False and not status['failure'] and status['terminal']['failed'] is False
    assert read(out/'protocol.json')==spec and read(out/'terminal.json')==status['terminal']
    assert read(out/'inputs-before.json')==read(out/'inputs-after.json')==spec['hashes']
    assert read(out/'linux-preflight.json')['passed'] and not list(out.rglob('failure.json'))
    records=[r for r in read(ROOT/spec['dataset']) if r['split']=='development'];assert len(records)==72
    sealed=read(out/'fits-sealed.json');all_values={};all_gates={};initials=defaultdict(set);compared=0;maximum=0.
    for fit in spec['fits']:
        folder=out/fit['name'];assert sha(folder/'final.pt')==sealed[fit['name']]
        payload=torch.load(folder/'final.pt',map_location='cpu',weights_only=True)
        assert (payload['seed'],payload['arm'],payload['encoder'],payload['steps'])==(fit['seed'],fit['arm'],fit['encoder'],4096)
        completion=read(folder/'fit-complete.json');assert completion['steps']==4096 and completion['contextsDrawn']==65536
        assert completion['cpus']==fit['cpus'] and completion['checkpointSha256']==sealed[fit['name']]
        assert completion['games']==(68 if fit['arm']=='narrow' else 463)
        assert [read(p)['step'] for p in sorted(folder.glob('step-*.json'))]==list(range(128,4097,128))
        assert read(folder/'terminal.json')['failed'] is False;initials[fit['seed']].add(completion['initialStateSha256'])
        model=RootMarginalScorer().eval();model.load_state_dict(payload['state'])
        predictions=read(folder/'evaluation/predictions.json');lookup={r['id']:r for r in predictions}
        assert set(lookup)=={r['id'] for r in records}
        groups={f:defaultdict(list) for f in FIELDS};counts=defaultdict(int)
        for record in records:
            prediction=lookup[record['id']];assert sha(ROOT/prediction['path'])==prediction['sha256']
            with np.load(ROOT/record['path'],allow_pickle=False) as a,np.load(ROOT/prediction['path'],allow_pickle=False) as b:
                assert b['weights'].shape==a['valid'].shape
                inferred=np.zeros_like(b['weights']);game={f:{arm:[] for arm in ARMS} for f in FIELDS}
                with torch.no_grad():
                    for at in range(0,record['contexts'],16):
                        end=min(record['contexts'],at+16);width=int(a['valid'][at:end].sum(1).max())
                        alpha=model(torch.tensor(a[fit['encoder']+'-history'][at:end]),torch.tensor(a[fit['encoder']+'-spatial'][at:end]),
                            torch.tensor(a['tokens'][at:end,:width],dtype=torch.long),torch.tensor(a['multiplicity'][at:end,:width]),torch.tensor(a['valid'][at:end,:width]))
                        inferred[at:end,:width]=alpha.numpy()
                for i in range(record['contexts']):
                    valid=a['valid'][i];tokens=a['tokens'][i,valid];target=a['target'][i];hidden=a['hidden'][i]
                    discrepancy=float(np.abs(inferred[i]-b['weights'][i]).max());maximum=max(maximum,discrepancy);assert discrepancy<2e-6
                    assert (b['weights'][i,~valid]==0).all();compared+=1;present=(tokens==target).all(1)
                    for arm in ARMS:
                        weights=b['weights'][i,valid] if arm=='marginal' else a[(fit['encoder'] if arm=='raw' else arm)+'-baseline'][i,valid]
                        assert np.isfinite(weights).all() and (weights>0).all() and abs(weights.sum()-1)<1e-6
                        if arm=='marginal':assert (weights>=.5/len(weights)-1e-7).all()
                        probabilities=np.asarray([(weights[:,None]*(tokens==category)).sum(0) for category in range(7)]).T
                        error=(probabilities**2).sum(1)+1-2*probabilities[np.arange(64),target]
                        for field,mask in [('hiddenBrier',hidden),('occupiedBrier',hidden&(target!=0)),('emptyBrier',hidden&(target==0))]:
                            if mask.any():game[field][arm].append(float(error[mask].mean()))
                        if present.any():game['presentPlacementNll'][arm].append(float(-np.log(weights[present].sum())))
                for field,values in game.items():
                    if values['uniform']:
                        counts[field]+=len(values['uniform']);groups[field][record['group']].append({arm:float(np.mean(v)) for arm,v in values.items()})
        saved=read(folder/'evaluation/metrics.json')['development'];saved_groups=read(folder/'evaluation/group-values.json');all_values[fit['name']]={}
        for field,pairs in groups.items():
            names=sorted(pairs);values={arm:np.asarray([sum(g[arm] for g in pairs[k])/len(pairs[k]) for k in names]) for arm in ARMS}
            row=saved[field];assert row['groups']==len(names) and row['contexts']==counts[field]
            assert saved_groups[field]['groups']==names
            for arm in ARMS:
                assert abs(values[arm].mean()-row['means'][arm])<1e-10
                assert np.max(np.abs(values[arm]-saved_groups[field]['values'][arm]))<1e-10
            for base in ARMS[:-1]:
                delta=values[base]-values['marginal'];ci=interval(delta,spec['bootstrapSeed']);gain=row['gains'][base]
                assert abs(gain['mean']-delta.mean())<1e-10 and np.max(np.abs(ci-gain['paired95']))<1e-10
            all_values[fit['name']][field]=(names,values['marginal'])
        h=saved['hiddenBrier'];checks={'coverage':h['groups']>=24 and h['contexts']>=1000 and saved['presentPlacementNll']['contexts']>=300}
        for base in ('uniform','structure'):
            checks['hiddenGainVs'+base]=(h['means'][base]-h['means']['marginal'])>=.02*h['means'][base]
            checks['positiveIntervalVs'+base]=h['gains'][base]['paired95'][0]>0
        for base in ARMS[:-1]:
            for field in FIELDS:checks[field+'NoWorseVs'+base]=saved[field]['means']['marginal']<=saved[field]['means'][base]
        expected=dict(passed=all(checks.values()),checks=checks,developmentOnly=True,admitsFreshPredictionValidationOnly=True)
        assert expected==read(folder/'evaluation/gate.json');all_gates[fit['name']]=expected
    assert all(len(x)==1 for x in initials.values())
    gate=read(out/'gate.json');assert gate==status['gate'] and gate['fits']==all_gates
    cohort=[]
    for seed in initials:
        comparison=gate['comparisons'][str(seed)];checks={}
        for field in FIELDS:
            ng,narrow=all_values['narrow-'+str(seed)][field];bg,broad=all_values['broad-'+str(seed)][field];assert ng==bg
            delta=narrow-broad;ci=interval(delta,spec['bootstrapSeed']);row=comparison['results'][field]
            assert abs(row['gain']-delta.mean())<1e-10 and np.max(np.abs(ci-row['paired95']))<1e-10
            checks[field+'NoWorseVsNarrow']=float(delta.mean())>=0
        checks['positiveHiddenIntervalVsNarrow']=comparison['results']['hiddenBrier']['paired95'][0]>0
        assert comparison['checks']==checks and comparison['passed']==all(checks.values())
        cohort.append(comparison['passed'] and all_gates['broad-'+str(seed)]['passed'])
    assert gate['passed']==all(cohort)
    return dict(passed=True,models=4,contextsReexecuted=compared,maximumScoreError=maximum,pairedInitialStatesMatch=True,
        equalWorkVerified=True,allMetricsAndBootstrapReviewed=True,gateReconstructed=True,developmentGatePassed=gate['passed'],strengthEvidence=False)


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);a=p.parse_args();plan=read(a.plan)
    out=ROOT/plan['output'];out.mkdir(exist_ok=False);start=time.monotonic()
    try:
        with compute_slot(plan['id']):
            for n,d in plan['hashes'].items():assert sha(ROOT/n)==d,n
            setup();result=audit(plan)
            for n,d in plan['hashes'].items():assert sha(ROOT/n)==d,n
            result.update(checkedAt=datetime.now(timezone.utc).isoformat(),seconds=time.monotonic()-start,inputPins=len(plan['hashes']))
            save(out/'review.json',result);print(__import__('json').dumps(result,indent=2))
    except BaseException as error:save(out/'failure.json',dict(error=repr(error)));raise


if __name__=='__main__':main()

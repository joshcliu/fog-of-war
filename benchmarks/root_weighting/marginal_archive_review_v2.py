"""Closed-study audit: reexecute scores and independently aggregate error/gates."""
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


def check(plan):
    spec=read(ROOT/plan['studyProtocol']);out=ROOT/spec['output'];status=read(ROOT/plan['closedStatus'])
    assert status['state']['id']==spec['id'] and status['state']['status']=='completed' and status['state']['exitCode']==0
    assert status['processPresent'] is False and not status['failure'] and status['terminal']['failed'] is False
    assert read(out/'protocol.json')==spec and read(out/'terminal.json')==status['terminal']
    assert read(out/'inputs-before.json')==read(out/'inputs-after.json')==spec['hashes']
    assert read(out/'linux-preflight/review.json')['passed']
    assert not list(out.rglob('failure.json'))
    records=read(ROOT/spec['dataset']);sealed=read(out/'fits-sealed.json');compared=0;maximum=0.;expected_fits={}
    for fit in spec['fits']:
        folder=out/str(fit['seed']);assert sha(folder/'final.pt')==sealed[str(fit['seed'])]
        payload=torch.load(folder/'final.pt',map_location='cpu',weights_only=True)
        assert (payload['seed'],payload['encoder'],payload['epochs'])==(fit['seed'],fit['encoder'],24)
        completion=read(folder/'fit-complete.json');assert len(completion['epochs'])==24
        assert [r['epoch'] for r in completion['epochs']]==list(range(1,25))
        assert completion['cpus']==fit['cpus'] and completion['checkpointSha256']==sealed[str(fit['seed'])]
        assert read(folder/'terminal.json')['failed'] is False
        model=RootMarginalScorer().eval();model.load_state_dict(payload['state'])
        predictions=read(folder/'evaluation/predictions.json');lookup={r['id']:r for r in predictions}
        assert len(lookup)==len(records)==144
        fields=('hiddenBrier','occupiedBrier','emptyBrier','presentPlacementNll');arms=('uniform','structure','raw','marginal')
        groups={s:{field:defaultdict(list) for field in fields} for s in ('fit','development')}
        counts={s:defaultdict(int) for s in groups}
        for record in records:
            prediction=lookup[record['id']];assert sha(ROOT/prediction['path'])==prediction['sha256']
            with np.load(ROOT/record['path'],allow_pickle=False) as a,np.load(ROOT/prediction['path'],allow_pickle=False) as b:
                assert b['weights'].shape==a['valid'].shape
                game={f:{arm:[] for arm in arms} for f in fields}
                predicted=np.zeros_like(b['weights'])
                with torch.no_grad():
                    for at in range(0,record['contexts'],16):
                        stop=min(record['contexts'],at+16);width=int(a['valid'][at:stop].sum(1).max())
                        expected=model(torch.tensor(a[fit['encoder']+'-history'][at:stop]),
                            torch.tensor(a[fit['encoder']+'-spatial'][at:stop]),
                            torch.tensor(a['tokens'][at:stop,:width],dtype=torch.long),
                            torch.tensor(a['multiplicity'][at:stop,:width]),torch.tensor(a['valid'][at:stop,:width]))
                        predicted[at:stop,:width]=expected.numpy()
                for i in range(record['contexts']):
                    valid=a['valid'][i];tokens=a['tokens'][i,valid];actual=a['target'][i];hidden=a['hidden'][i]
                    alpha=predicted[i,valid]
                    error=float(np.abs(alpha-b['weights'][i,valid]).max());maximum=max(maximum,error);assert error<2e-6
                    assert (b['weights'][i,~valid]==0).all();compared+=1
                    matches=np.all(tokens==actual,axis=1)
                    for arm in arms:
                        w=b['weights'][i,valid] if arm=='marginal' else a[(fit['encoder'] if arm=='raw' else arm)+'-baseline'][i,valid]
                        assert np.isfinite(w).all() and (w>0).all() and abs(w.sum()-1)<1e-6
                        # Independent weighted category indicators, not training's
                        # one-hot einsum or the scoring worker's bincount path.
                        probs=np.array([(w[:,None]*(tokens==piece)).sum(0) for piece in range(7)]).T
                        square_error=(probs*probs).sum(1)+1-2*probs[np.arange(64),actual]
                        for f,mask in [('hiddenBrier',hidden),('occupiedBrier',hidden&(actual!=0)),('emptyBrier',hidden&(actual==0))]:
                            if mask.any():game[f][arm].append(float(square_error[mask].mean()))
                        if matches.any():game['presentPlacementNll'][arm].append(float(-np.log(w[matches].sum())))
                for field,values in game.items():
                    if values['uniform']:
                        groups[record['split']][field][record['group']].append({arm:float(np.mean(v)) for arm,v in values.items()})
                        counts[record['split']][field]+=len(values['uniform'])
        saved=read(folder/'evaluation/metrics.json')
        for split,fields_data in groups.items():
            for field,pairs in fields_data.items():
                row=saved[split][field];assert row['groups']==len(pairs) and row['contexts']==counts[split][field]
                values={arm:np.array([sum(g[arm] for g in games)/len(games) for _,games in sorted(pairs.items())]) for arm in arms}
                for arm in arms:assert abs(values[arm].mean()-row['means'][arm])<1e-10
                draws=np.random.default_rng(spec['bootstrapSeed']).integers(0,len(pairs),(10000,len(pairs)))
                matrix=np.stack([np.bincount(x,minlength=len(pairs)) for x in draws])
                for base in arms[:-1]:
                    delta=values[base]-values['marginal'];ci=np.quantile(np.einsum('ij,j->i',matrix,delta,optimize=False)/len(pairs),[.025,.975]);gain=row['gains'][base]
                    assert abs(gain['mean']-delta.mean())<1e-10 and np.max(np.abs(ci-gain['paired95']))<1e-10
        v=saved['development'];h=v['hiddenBrier'];checks={}
        checks['coverage']=h['groups']>=24 and h['contexts']>=1000 and v['presentPlacementNll']['contexts']>=300
        for base in ('uniform','structure'):
            checks['hiddenGainVs'+base]=(h['means'][base]-h['means']['marginal'])>=.02*h['means'][base]
            checks['positiveIntervalVs'+base]=h['gains'][base]['paired95'][0]>0
        for base in ('uniform','structure','raw'):
            for field in fields:checks[field+'NoWorseVs'+base]=v[field]['means']['marginal']<=v[field]['means'][base]
        expected=dict(passed=all(checks.values()),checks=checks,developmentOnly=True,admitsFreshPredictionValidationOnly=True)
        assert expected==read(folder/'evaluation/gate.json');expected_fits[str(fit['seed'])]=expected
    gate=read(out/'gate.json');assert gate==status['gate'] and gate['fits']==expected_fits and gate['passed']==all(x['passed'] for x in expected_fits.values())
    return dict(passed=True,models=len(spec['fits']),contextsReexecuted=compared,maximumScoreError=maximum,
        allPairMetricsAndBootstrapReviewed=True,gateReconstructed=True,developmentGatePassed=gate['passed'],newStrengthEvidence=False)


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);a=p.parse_args();plan=read(a.plan)
    out=ROOT/plan['output'];out.mkdir(exist_ok=False);start=time.monotonic()
    try:
        with compute_slot(plan['id']):
            for name,digest in plan['hashes'].items():assert sha(ROOT/name)==digest,name
            setup();result=check(plan)
            for name,digest in plan['hashes'].items():assert sha(ROOT/name)==digest,name
            result.update(checkedAt=datetime.now(timezone.utc).isoformat(),seconds=time.monotonic()-start,inputPins=len(plan['hashes']))
            save(out/'review.json',result);print(result)
    except BaseException as error:save(out/'failure.json',dict(error=repr(error)));raise


if __name__=='__main__':main()

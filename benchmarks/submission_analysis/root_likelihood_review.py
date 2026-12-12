"""Independently reconstruct saved finite-root metrics; no neural inference."""
import argparse
from collections import defaultdict
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
import numpy as np
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_analysis.root_likelihood_diagnostic import read,sha,save


def review(plan):
    root=ROOT/plan['studyOutput']; spec=read(root/'protocol.json'); result=read(root/'review.json')
    assert result['passedExecution'] and not (root/'failure.json').exists()
    assert sha(root/'predictions.npz')==result['predictionsSha256']
    assert sha(root/'games.json')==result['gamesSha256']
    games=read(root/'games.json'); names=['uniform','structure']+[m['name'] for m in spec['models']]
    metrics={field:defaultdict(list) for field in result['metrics']}
    counts={field:0 for field in metrics}; validated=roots=0
    with np.load(root/'predictions.npz',allow_pickle=False) as archive:
        for game in games:
            byfield={field:{name:[] for name in names} for field in metrics}
            for row in game['decisions']:
                if not row['roots']:continue
                key=row['rawKey']; tokens=archive[key+'-tokens']; target=archive[key+'-target']; hidden=archive[key+'-hidden']
                _,inverse,multiplicity=np.unique(tokens,axis=0,return_inverse=True,return_counts=True)
                n,k=len(tokens),len(multiplicity); assert (n,k)==(row['roots'],row['distinctPlacements'])
                roots+=n; validated+=1
                matches=np.all(tokens==target,axis=1)
                assert bool(matches.any())==row['actualPlacementPresent']
                assert row['eligible']==bool(row['ply']>=spec['minimumPly'] and hidden.any() and k>1)
                alpha={name:archive[key+'-'+name+'-weights'] for name in names}
                for name in names:
                    if name=='uniform':expected=np.ones(n)/n
                    else:
                        if name=='structure':mass=np.ones(k)/k
                        else:
                            scores=archive[key+'-'+name+'-logp']
                            unique=np.array([scores[np.flatnonzero(inverse==i)[0]] for i in range(k)])
                            assert np.array_equal(scores,unique[inverse])
                            mass=np.exp(unique-unique.max());mass/=mass.sum()
                        expected=spec['uniformFraction']/n+(1-spec['uniformFraction'])*mass[inverse]/multiplicity[inverse]
                    assert np.max(np.abs(expected-alpha[name]))<1e-12
                    assert np.isfinite(alpha[name]).all() and (alpha[name]>0).all() and abs(alpha[name].sum()-1)<1e-12
                    # Separate category-wise weighted counts from the inference code.
                    marginal=np.stack([np.bincount(tokens[:,s],weights=alpha[name],minlength=7) for s in range(64)])
                    squared=np.square(marginal).sum(1)+1-2*marginal[np.arange(64),target]
                    occupied=hidden&(target>0)
                    values=dict(hiddenBrier=float(squared[hidden].mean()) if hidden.any() else None,
                        occupiedBrier=float(squared[occupied].mean()) if occupied.any() else None,
                        presentPlacementNll=float(-np.log(alpha[name][matches].sum())) if matches.any() else None)
                    for field,value in values.items():
                        actual=row['scores'][name][field]
                        assert (actual is None and value is None) or abs(actual-value)<1e-12
                        if row['eligible'] and value is not None:byfield[field][name].append(value)
            for field,values in byfield.items():
                if values['uniform']:
                    counts[field]+=len(values['uniform'])
                    metrics[field][game['group']].append({name:sum(xs)/len(xs) for name,xs in values.items()})
    for field,groups in metrics.items():
        saved=result['metrics'][field]; assert saved['contexts']==counts[field] and saved['groups']==len(groups)
        values={name:np.array([sum(g[name] for g in gs)/len(gs) for _,gs in sorted(groups.items())]) for name in names}
        rng=np.random.default_rng(spec['bootstrapSeed']); draws=rng.integers(0,len(groups),(10000,len(groups)))
        countmatrix=np.stack([np.bincount(row,minlength=len(groups)) for row in draws])
        for name in names:
            assert abs(values[name].mean()-saved['values'][name]['mean'])<1e-12
            if name in ('uniform','structure'):continue
            for baseline in ('uniform','structure'):
                delta=values[baseline]-values[name]
                ci=np.quantile(np.dot(countmatrix,delta)/len(groups),[.025,.975])
                assert np.max(np.abs(ci-saved['values'][name]['gainVs'+baseline]['paired95']))<1e-12
    return dict(passed=True,games=len(games),nonemptyDecisions=validated,roots=roots,
        allWeightsAndMetricsReconstructed=True,independentBootstrapCountArithmetic=True,
        modelsReexecuted=False,descriptiveOnly=True,strengthEvidence=False)


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);a=p.parse_args();plan=read(a.plan)
    out=ROOT/plan['output'];out.mkdir(exist_ok=False);start=time.monotonic()
    try:
        with compute_slot(plan['id']):
            for name,digest in plan['hashes'].items():assert sha(ROOT/name)==digest,name
            result=review(plan)
            for name,digest in plan['hashes'].items():assert sha(ROOT/name)==digest,name
            result.update(checkedAt=datetime.now(timezone.utc).isoformat(),seconds=time.monotonic()-start,sourcePins=len(plan['hashes']))
            save(out/'review.json',result);print(json.dumps(result,indent=2))
    except BaseException as error:
        save(out/'failure.json',dict(error=repr(error)));raise


if __name__=='__main__':main()

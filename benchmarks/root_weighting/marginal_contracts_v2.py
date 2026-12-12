"""Independent cached-data binding audit and fixed consumed-fixture fit check."""
import argparse
from collections import Counter
from copy import deepcopy
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
import numpy as np
import torch
from benchmarks.compute_slot import compute_slot
from benchmarks.root_weighting.marginal_fit_v2 import read,save,sha,load,training_indices,batch,optimize,gates,setup
from research.selfplay.root_marginal_v2 import RootMarginalScorer,marginal_loss


def review_data(plan):
    foundation=read(ROOT/plan['foundationProtocol']);folder=ROOT/foundation['output']
    assert read(folder/'review.json')['passed'] and not (folder/'failure.json').exists()
    records=read(folder/'dataset.json'); by_id={r['id']:r for r in records};assert len(by_id)==len(records)==144
    counts=Counter();groups={};zeros=[]
    for cohort in foundation['cohorts']:
        source=ROOT/cohort['evaluation'];games=read(source/'games.json');seen=set()
        with np.load(source/'predictions.npz',allow_pickle=False) as original:
            for game in games:
                rec=by_id[game['id']];seen.add(rec['group']);assert rec['split']==cohort['split'] and rec['group']==game['group'] and rec['side']==game['side']
                chosen=[r for r in game['decisions'] if r.get('eligible')]
                assert len(chosen)==rec['contexts'] and sha(ROOT/rec['path'])==rec['sha256']
                with np.load(ROOT/rec['path'],allow_pickle=False) as cache:
                    assert cache['plies'].tolist()==[r['ply'] for r in chosen]
                    if not chosen:
                        assert cache['tokens'].shape==(0,0,64) and cache['target'].shape==(0,64)
                        assert rec['zeroContextReason'];zeros.append(rec['id'])
                    for i,row in enumerate(chosen):
                        n=row['roots'];key=row['rawKey'];t=original[key+'-tokens']
                        assert cache['valid'][i,:n].all() and not cache['valid'][i,n:].any()
                        for name in ('tokens','target','hidden'):
                            value=cache[name][i,:n] if name=='tokens' else cache[name][i]
                            assert np.array_equal(value,original[key+'-'+name])
                        multiplicity=Counter(x.tobytes() for x in t)
                        assert cache['multiplicity'][i,:n].tolist()==[multiplicity[x.tobytes()] for x in t]
                        for name in ('uniform','structure',*[e['name'] for e in foundation['encoders']]):
                            assert np.array_equal(cache[name+'-baseline'][i,:n],original[key+'-'+name+'-weights'])
                        counts[rec['split']]+=1
        groups[cohort['split']]=seen
    assert not set.intersection(*groups.values())
    for split,gs in groups.items():
        assert len(gs)==36
        for group in gs:assert {r['side'] for r in records if r['split']==split and r['group']==group}=={'white','black'}
    return dict(passed=True,games=144,contexts=dict(counts),zeroContextGames=zeros,sourceBindings=True,groupsDisjoint=True)


def mechanics(plan,out):
    torch.manual_seed(plan['seed']);encoder='raw-2101132001'
    games=load(plan['dataset'],'fit',encoder)[:4]
    indices=training_indices(games)
    pair_mass=Counter()
    for g,i,w in indices:pair_mass[games[g][0]['group']]+=w
    assert max(pair_mass.values())-min(pair_mass.values())<1e-12
    model=RootMarginalScorer()
    def objective():
        model.eval();value=0.
        with torch.no_grad():
            for at in range(0,len(indices),16):
                inp,label,w=batch(games,indices[at:at+16],encoder)
                value+=float((marginal_loss(model(*inp),inp[2],*label)*w).sum())
        return value
    before=objective()
    spec=dict(epochs=2,learningRate=.001,weightDecay=.0001,batchContexts=16,gradientCap=1.)
    epochs=optimize(model,games,encoder,spec,plan['seed'])
    after=objective();assert np.isfinite(after)
    path=out/'fixture.pt'
    with path.open('xb') as f:torch.save(model.state_dict(),f)
    restored=RootMarginalScorer();restored.load_state_dict(torch.load(path,weights_only=True))
    inp,_,_=batch(games,indices[:16],encoder)
    with torch.no_grad(): assert torch.equal(model(*inp),restored(*inp))
    result={'development':{}}
    for field in ('hiddenBrier','occupiedBrier','emptyBrier','presentPlacementNll'):
        result['development'][field]=dict(groups=36,contexts=2000,means=dict(uniform=.5,structure=.5,raw=.49,marginal=.48),
            gains={b:dict(mean=.02,paired95=[.001,.04]) for b in ('uniform','structure','raw')})
    assert gates(result)['passed'];rejected=0
    for field in result['development']:
        for base in ('uniform','structure','raw'):
            bad=deepcopy(result);bad['development'][field]['means'][base]=.47
            assert not gates(bad)['passed'];rejected+=1
    for base in ('uniform','structure'):
        for attribute in ('small','interval'):
            bad=deepcopy(result);gain=bad['development']['hiddenBrier']['gains'][base]
            if attribute=='small':gain['mean']=.009
            else:gain['paired95'][0]=0
            assert not gates(bad)['passed'];rejected+=1
    return dict(passed=True,fixtureGames=len(games),fixtureEpochs=2,trainingOnly=True,initialLoss=before,finalLoss=after,
        checkpointParity=True,pairObjectiveMass=dict(pair_mass),rejectedGateCases=rejected,qualifiedModelSelected=False)


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);a=p.parse_args();plan=read(a.plan)
    out=ROOT/plan['output'];out.mkdir(exist_ok=False);start=time.monotonic()
    try:
        with compute_slot(plan['id']):
            for name,digest in plan['hashes'].items():assert sha(ROOT/name)==digest,name
            setup();data=review_data(plan);fixture=mechanics(plan,out)
            for name,digest in plan['hashes'].items():assert sha(ROOT/name)==digest,name
            save(out/'review.json',dict(passed=True,data=data,fixture=fixture,seconds=time.monotonic()-start,sourcePins=len(plan['hashes']),strengthEvidence=False))
            print(read(out/'review.json'))
    except BaseException as error:save(out/'failure.json',dict(error=repr(error)));raise


if __name__=='__main__':main()

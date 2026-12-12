"""Terminal review of private last-sighting inputs and matched recurrent models."""
import argparse
from collections import Counter
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
def read(path):return json.loads(Path(path).read_text())
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def metrics(probabilities,target):
    """Independent loss calculation, including equal decision/game weighting."""
    import numpy as np
    y=target['labels'];p=probabilities.astype(np.float64);result={'decisions':len(y)}
    assert np.isfinite(p).all() and (p>=0).all() and np.max(np.abs(p.sum(-1)-1))<1e-6
    for name,mask in [('hidden',target['masks']),('recent',target['recent']),('occupied',target['masks']&(y>0))]:
        nll=[];brier=[];result[name+'Squares']=int(mask.sum())
        for j,selected in enumerate(mask):
            if not selected.any():continue
            indices=np.flatnonzero(selected);q=p[j,indices];label=y[j,indices]
            nll.append(float(-np.log(np.maximum(q[np.arange(len(q)),label],1e-12)).mean()))
            onehot=np.eye(7)[label];brier.append(float(np.square(q-onehot).sum(-1).mean()))
        result[name+'Nll']=float(np.mean(nll)) if nll else None
        result[name+'Brier']=float(np.mean(brier)) if brier else None
    return result


def compare(a,b):
    assert a.keys()==b.keys(),(a.keys(),b.keys())
    for k,v in a.items():
        if v is None:assert b[k] is None
        else:assert abs(v-b[k])<=3e-6,(k,v,b[k])


def reference_sightings(features):
    """Independent NumPy overwrite/age reconstruction of each private prefix."""
    import numpy as np
    last=np.full(64,7,dtype=np.int64);age=np.full(64,64,dtype=np.int64)
    output=[]
    for event in features:
        contents=event.reshape(event.shape[0],64)
        visible=np.flatnonzero(contents[12]>0)
        age=np.minimum(age+1,64)
        for square in visible:
            enemy=np.flatnonzero(contents[6:12,square]>0)
            assert len(enemy)<=1
            last[square]=int(enemy[0])+1 if len(enemy) else 0
            age[square]=0
        planes=np.zeros((9,64),np.float32)
        planes[last,np.arange(64)]=1
        planes[8]=age/64
        output.append(planes.reshape(9,8,8))
    return np.array(output)


def main():
    import numpy as np
    import torch
    from research.selfplay.bot import load
    from research.selfplay.sighting_belief import SightingBelief,private_batch,sighting_planes
    from research.selfplay.episodes import PlayerEpisode,state_digest
    from research.selfplay.learner import audit_behavior
    from research.selfplay.league import allocate
    from benchmarks.selfplay_foundation.audit_league import audit_collection
    from benchmarks.selfplay_foundation.belief_targets import annotate
    from benchmarks.selfplay_foundation.sighting_belief_probe import summarize
    parser=argparse.ArgumentParser();parser.add_argument('--plan',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    torch.set_num_threads(1);started=time.monotonic();plan=read(args.plan);folder=ROOT/plan['output'];gate=read(folder/'gate.json')
    job=read(ROOT/'results/local-jobs'/plan['id']/'state.json')
    assert job['status']=='completed' and job['returncode']==0
    assert gate['executionComplete'] and gate['planSha256']==sha(args.plan)
    assert read(folder/'protocol.json')==plan and read(folder/'contracts.json')['returncode']==0
    assert sha(folder/'environment.txt')==plan['runtime']['freezeSha256']
    for path,value in plan['hashes'].items():assert sha(ROOT/path)==value,path
    actor=load(ROOT/plan['actor']['path']).cpu().eval();assert state_digest(actor)==plan['actor']['stateDigest']
    models={}
    for name in ('sighting','control'):
        checkpoint=gate['checkpoints'][name];path=ROOT/checkpoint['path']
        assert sha(path)==checkpoint['sha256']
        data=torch.load(path,map_location='cpu',weights_only=True)
        assert data['mode']==name and data['sourcePlanSha256']==sha(args.plan)
        model=SightingBelief(data['memorySize']).cpu().eval();model.load_state_dict(data['state'])
        assert state_digest(model)==checkpoint['stateDigest'];models[name]=model
    fit=read(folder/'fit.json');assert fit['epochs']==plan['fit']['epochs']
    expected_steps=int(np.ceil(plan['splits']['train']['games']/plan['fit']['batchGames']))
    assert fit['optimizerStepsPerModel']==expected_steps*fit['epochs']
    assert fit['parameterCount']==sum(p.numel() for p in models['sighting'].parameters())
    for epoch in range(1,fit['epochs']+1):
        row=read(folder/f'epoch-{epoch:02d}.json');assert row['epoch']==epoch
        for name in models:
            assert len(row['models'][name])==expected_steps
            assert all(np.isfinite(r['loss']) and np.isfinite(r['gradientNorm']) for r in row['models'][name])
    prior=read(folder/'prior.json');counts=np.full((64,7),plan['fit']['priorPseudocount'],np.float64)
    assert prior['pseudocount']==plan['fit']['priorPseudocount'];prior_p=np.array(prior['probabilities'])
    seen=set();totals={};evidence={};reconstructed={};max_error=0.
    for split,spec in plan['splits'].items():
        counter=Counter();rows=[];prediction_index=0
        predictions=np.load(folder/(split+'-predictions.npz'),allow_pickle=False) if split!='train' else None
        saved=read(folder/(split+'-metrics.json')) if split!='train' else None
        for index,seeds in enumerate(spec['batches']):
            assert not seen.intersection(seeds);seen.update(seeds)
            batch=folder/split/f'batch-{index:03d}'
            allocation=allocate(seeds,len(seeds)//4,['warm'],np.random.default_rng(spec['allocationSeed']+index))
            request=[dict(seed=s.seed,learnerWhite=s.learner_white,opponent=s.opponent) for s in allocation]
            assert read(batch/'request.json')==request
            collection=read(batch/'collection.json')
            assert read(batch/'private-audit.json')==audit_collection(collection,request,plan['actor']['stateDigest'],
                {'current':plan['actor']['stateDigest'],'warm':plan['opponent']['stateDigest']})
            episodes=[]
            with np.load(batch/'private-histories.npz',allow_pickle=False) as data:
                assert len(data.files)==8*len(allocation)
                for i,match in enumerate(allocation):
                    prefix=f'p{i}_';seed,side,reward=data[prefix+'metadata']
                    assert int(seed)==match.seed and bool(side)==match.learner_white
                    lengths=data[prefix+'action_lengths'];flat=data[prefix+'actions'];assert lengths.sum()==len(flat)
                    actions=tuple(np.split(flat,np.cumsum(lengths)[:-1]))
                    episodes.append(PlayerEpisode(int(seed),bool(side),data[prefix+'features'],data[prefix+'steps'],
                        actions,data[prefix+'selected'],data[prefix+'logprob'],data[prefix+'values'],float(reward)))
            audit_behavior(actor,episodes,plan['actor']['stateDigest'],'cpu')
            for episode in episodes:
                expected_cache=reference_sightings(episode.features)
                with torch.no_grad():
                    actual_cache=sighting_planes(torch.tensor(episode.features[:,None]))[:,0].numpy()
                np.testing.assert_array_equal(actual_cache,expected_cache)
                counter.update(privateEvents=len(episode.features),cacheSquareEvents=len(episode.features)*64)
            targets=annotate(episodes,collection['games'])
            with np.load(batch/'targets.npz',allow_pickle=False) as archive:
                assert len(archive.files)==3*len(episodes)
                for i,(episode,target) in enumerate(zip(episodes,targets)):
                    for k,v in target.items():np.testing.assert_array_equal(v,archive[f'p{i}_{k}'])
                    counter.update(games=1,decisions=len(episode.selected),hiddenSquares=int(target['masks'].sum()),
                                   occupiedSquares=int((target['masks']&(target['labels']>0)).sum()))
                    if split=='train':
                        mask=target['masks'];labels=target['labels']
                        valid=mask.any(-1);n=int(valid.sum())
                        for j in np.flatnonzero(valid):
                            selected=np.flatnonzero(mask[j]);counts[selected,labels[j,selected]]+=1/(n*len(selected))
                    else:
                        row=dict(seed=episode.seed,white=episode.side)
                        for name,model in models.items():
                            with torch.no_grad():p=private_batch(model,[episode],use_sightings=name=='sighting').softmax(-1).numpy()
                            expected=predictions[f'p{prediction_index}_{name}']
                            error=float(np.abs(p-expected).max());max_error=max(max_error,error);assert error<=1e-7
                            row[name]=metrics(p,target)
                        row['prior']=metrics(np.broadcast_to(prior_p,(*target['labels'].shape,7)),target)
                        actual=saved['games'][prediction_index]
                        assert actual['seed']==row['seed'] and actual['white']==row['white']
                        for name in ('sighting','control','prior'):compare(row[name],actual[name])
                        rows.append(row);prediction_index+=1
            for path in batch.iterdir():
                if path.is_file():evidence[str(path.relative_to(ROOT))]=sha(path)
        assert counter['games']==spec['games'];totals[split]=dict(counter)
        if split=='train':
            np.testing.assert_allclose(prior_p,counts/counts.sum(-1,keepdims=True),rtol=1e-10,atol=1e-12)
            assert fit['trainGames']==counter['games'] and fit['trainDecisions']==counter['decisions']
        else:
            assert len(predictions.files)==2*prediction_index;predictions.close()
            assert len(saved['games'])==prediction_index and saved['checkpoints']==gate['checkpoints']
            summary=summarize(rows,plan['validityGate'])
            for key in ('sighting','control','prior'):compare(summary[key],saved['metrics'][key]);compare(summary[key],gate['splits'][split][key])
            for key in summary:
                if key in ('sighting','control','prior'):continue
                assert abs(summary[key]-saved['metrics'][key])<=3e-6
                assert abs(summary[key]-gate['splits'][split][key])<=3e-6
            reconstructed[split]=summary
    assert gate['passed']==all(r['passed'] for r in reconstructed.values())
    for path,value in plan['hashes'].items():assert sha(ROOT/path)==value
    for path in folder.iterdir():
        if path.is_file():evidence[str(path.relative_to(ROOT))]=sha(path)
    result=dict(passed=True,predictiveGatePassed=gate['passed'],checkedAt=datetime.now(timezone.utc).isoformat(),
        sourcePinsVerified=len(plan['hashes']),planSha256=sha(args.plan),auditorSha256=sha(__file__),
        totals=totals,reconstructedMetrics=reconstructed,maxPredictionError=max_error,evidenceHashes=evidence,
        newGames=0,optimizerSteps=0,newPlayingCheckpoint=False,strengthEvidence=False,elapsedSeconds=time.monotonic()-started,
        limitations='Replays all private behavior, labels and final predictions; independently reconstructs all private sighting caches and recomputes categorical losses and prior. Does not retrain either optimizer trajectory. Marginals are not joint compatible boards.')
    with args.output.open('x') as handle:json.dump(result,handle,indent=2);handle.write('\n')
    print(json.dumps({k:v for k,v in result.items() if k not in ('evidenceHashes','reconstructedMetrics')},indent=2))


if __name__=='__main__':main()

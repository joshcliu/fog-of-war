"""Matched private last-sighting input ablation; no playing-policy updates."""
import argparse
import copy
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import resource
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))


def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def save(path,value):
    with Path(path).open('x') as handle:json.dump(value,handle,indent=2);handle.write('\n')


def game_metrics(probabilities,target):
    import numpy as np
    y=target['labels'];mask=target['masks'];recent=target['recent']
    if probabilities.shape != (*y.shape,7):raise ValueError('Prediction shape mismatch')
    if not np.isfinite(probabilities).all() or not np.allclose(probabilities.sum(-1),1,atol=1e-6):
        raise ValueError('Invalid categorical predictions')
    truth=np.take_along_axis(probabilities,y[...,None],axis=-1)[...,0]
    nll=-np.log(np.maximum(truth,1e-12))
    brier=(probabilities*probabilities).sum(-1)-2*truth+1
    result={}
    for name,selected in [('hidden',mask),('recent',recent),('occupied',mask&(y>0))]:
        valid=selected.any(-1)
        result[name+'Squares']=int(selected.sum())
        for metric,values in [('Nll',nll),('Brier',brier)]:
            result[name+metric]=float(((values*selected).sum(-1)[valid]/selected.sum(-1)[valid]).mean()) if valid.any() else None
    result['decisions']=len(y)
    return result


def summarize(rows,gate):
    import numpy as np
    result={'games':len(rows),'decisions':sum(r['sighting']['decisions'] for r in rows)}
    for model in ('sighting','control','prior'):
        result[model]={}
        for name in ('hidden','recent','occupied'):
            result[model][name+'Squares']=sum(r[model][name+'Squares'] for r in rows)
            for metric in ('Nll','Brier'):
                values=[r[model][name+metric] for r in rows if r[model][name+metric] is not None]
                result[model][name+metric]=float(np.mean(values)) if values else None
    rec=result['sighting'];reset=result['control'];prior=result['prior']
    result['relativeNllVsControl']=1-rec['hiddenNll']/reset['hiddenNll']
    result['relativeNllVsPrior']=1-rec['hiddenNll']/prior['hiddenNll']
    result['relativeBrierVsControl']=1-rec['hiddenBrier']/reset['hiddenBrier']
    result['relativeRecentNllVsControl']=1-rec['recentNll']/reset['recentNll'] if reset['recentNll'] else None
    result['passed']=bool(rec['occupiedSquares']>=gate['minOccupiedSquares']
        and rec['recentSquares']>=gate['minRecentSquares']
        and result['relativeNllVsControl']>=gate['minRelativeNllVsControl']
        and result['relativeNllVsPrior']>=gate['minRelativeNllVsPrior']
        and result['relativeBrierVsControl']>=gate['minRelativeBrierVsControl']
        and result['relativeRecentNllVsControl'] is not None
        and result['relativeRecentNllVsControl']>=gate['minRelativeRecentNllVsControl'])
    return result


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--plan',type=Path,required=True);args=parser.parse_args()
    plan=json.loads(args.plan.read_text())
    if os.environ.get('FOW_SIGHTING_PROBE_HELD')!='1':
        raise SystemExit(subprocess.call([sys.executable,str(ROOT/'benchmarks/compute_slot.py'),
            '--label',plan['id'],'--',sys.executable,str(Path(__file__).resolve()),'--plan',str(args.plan)],
            cwd=ROOT,env=dict(os.environ,FOW_SIGHTING_PROBE_HELD='1')))
    with (ROOT/'results/.compute-slot.lock').open('a+') as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:pass
        else:raise RuntimeError('Parent compute lock missing')
    assert plan['status']=='registered' and sys.platform==plan['resources']['platform']
    output=ROOT/plan['output'];output.mkdir(exist_ok=False);save(output/'protocol.json',plan)
    started=time.monotonic();summaries={};progress={}
    def check():
        if time.monotonic()-started>plan['wallSeconds']:raise TimeoutError('Sighting probe wall guard')
        if resource.getrusage(resource.RUSAGE_SELF).ru_maxrss>plan['resources']['maxRssBytes']:
            raise MemoryError('Sighting probe RSS guard')
    def record(message):
        check();progress.update(status=message,checkedAt=datetime.now(timezone.utc).isoformat(),elapsedSeconds=time.monotonic()-started)
        tmp=output/'progress.tmp';tmp.write_text(json.dumps(progress,indent=2)+'\n');tmp.replace(output/'progress.json')
    def verify():
        for path,value in plan['hashes'].items():
            if sha(ROOT/path)!=value:raise ValueError('Changed input: '+path)
        check()
    try:
        verify();record('preflight')
        freeze=subprocess.check_output([sys.executable,'-m','pip','freeze'],text=True)
        assert hashlib.sha256(freeze.encode()).hexdigest()==plan['runtime']['freezeSha256']
        (output/'environment.txt').write_text(freeze)
        with (output/'contracts.log').open('x') as handle:
            result=subprocess.run([sys.executable,'-m','unittest','discover','-s','tests','-p','test_selfplay_*belief*.py','-v'],
                cwd=ROOT,stdout=handle,stderr=subprocess.STDOUT,timeout=120)
        save(output/'contracts.json',dict(returncode=result.returncode))
        if result.returncode:raise RuntimeError('Sighting contracts failed')
        import numpy as np
        import torch
        from research.selfplay.bot import load
        from research.selfplay.sighting_belief import SightingBelief,private_batch
        from research.selfplay.belief_model import hidden_loss
        from research.selfplay.episodes import state_digest,save_private_batch,BatchAborted
        from research.selfplay.league import allocate,collect_opponents
        from benchmarks.selfplay_foundation.audit_league import audit_collection
        from benchmarks.selfplay_foundation.belief_targets import annotate
        torch.set_num_threads(1);torch.manual_seed(plan['modelSeed'])
        actor=load(ROOT/plan['actor']['path']).cpu().eval();opponent=load(ROOT/plan['opponent']['path']).cpu().eval()
        for policy,spec in ((actor,plan['actor']),(opponent,plan['opponent'])):
            assert state_digest(policy)==spec['stateDigest']
            for p in policy.parameters():p.requires_grad_(False)
        models={'sighting':SightingBelief(plan['fit']['memorySize']).cpu()}
        models['control']=copy.deepcopy(models['sighting'])
        initial=state_digest(models['sighting']);assert initial==state_digest(models['control'])
        optimizers={name:torch.optim.Adam(model.parameters(),lr=plan['fit']['learningRate']) for name,model in models.items()}
        def collect(split):
            spec=plan['splits'][split];folder=output/split;folder.mkdir();all_episodes=[];all_targets=[]
            for index,seeds in enumerate(spec['batches']):
                record(f'collecting {split} batch {index+1}')
                batch=folder/f'batch-{index:03d}';batch.mkdir()
                allocation=allocate(seeds,len(seeds)//4,['warm'],np.random.default_rng(spec['allocationSeed']+index))
                request=[dict(seed=s.seed,learnerWhite=s.learner_white,opponent=s.opponent) for s in allocation]
                save(batch/'request.json',request)
                try:
                    episodes,report=collect_opponents(actor,allocation,{'warm':opponent},'cpu',
                        plan['collection']['maxEpisodePlies'],plan['collection']['batchWallSeconds'])
                except BatchAborted as error:
                    save(batch/'failed-collection.json',error.audit);raise
                save(batch/'collection.json',report);save_private_batch(batch/'private-histories.npz',episodes)
                save(batch/'private-audit.json',audit_collection(report,request,plan['actor']['stateDigest'],
                    {'current':plan['actor']['stateDigest'],'warm':plan['opponent']['stateDigest']}))
                targets=annotate(episodes,report['games']);archive={}
                for i,target in enumerate(targets):
                    for key,value in target.items():archive[f'p{i}_{key}']=value
                with (batch/'targets.npz').open('xb') as handle:np.savez_compressed(handle,**archive)
                all_episodes.extend(episodes);all_targets.extend(targets)
                assert state_digest(actor)==plan['actor']['stateDigest'] and state_digest(opponent)==plan['opponent']['stateDigest']
            return all_episodes,all_targets

        episodes,targets=collect('train')
        # Position-specific empirical prior, learned only from training labels.
        counts=np.full((64,7),plan['fit']['priorPseudocount'],np.float64)
        for target in targets:
            y=target['labels'];mask=target['masks']
            weights=mask/np.maximum(mask.sum(-1,keepdims=True),1)/mask.any(-1).sum()
            for category in range(7):counts[:,category]+=(weights*(y==category)).sum(0)
        prior=counts/counts.sum(-1,keepdims=True);save(output/'prior.json',dict(probabilities=prior.tolist(),pseudocount=plan['fit']['priorPseudocount']))
        history=[];rng=np.random.default_rng(plan['optimizerSeed'])
        for epoch in range(plan['fit']['epochs']):
            order=rng.permutation(len(episodes));stats={name:[] for name in models}
            for start in range(0,len(order),plan['fit']['batchGames']):
                check();ids=order[start:start+plan['fit']['batchGames']]
                group=[episodes[int(i)] for i in ids];selected=[targets[int(i)] for i in ids]
                truth=torch.tensor(np.concatenate([t['labels'] for t in selected]));mask=torch.tensor(np.concatenate([t['masks'] for t in selected]))
                for name,model in models.items():
                    model.train();pred=private_batch(model,group,use_sightings=name=='sighting')
                    loss=hidden_loss(pred,truth,mask,[len(e.selected) for e in group])
                    if not torch.isfinite(loss):raise ValueError('Nonfinite belief loss')
                    optimizers[name].zero_grad(set_to_none=True);loss.backward()
                    norm=torch.nn.utils.clip_grad_norm_(model.parameters(),1.,error_if_nonfinite=True)
                    optimizers[name].step();stats[name].append(dict(loss=float(loss.detach()),gradientNorm=float(norm)))
                    if not all(torch.isfinite(p).all() for p in model.parameters()):raise ValueError('Nonfinite belief weights')
                    del pred,loss
            row=dict(epoch=epoch+1,models=stats);history.append(row)
            save(output/f'epoch-{epoch+1:02d}.json',row);record(f'completed fixed epoch {epoch+1}')
        save(output/'fit.json',dict(initialStateDigest=initial,epochs=plan['fit']['epochs'],trainGames=len(episodes),
             trainDecisions=sum(len(e.selected) for e in episodes),optimizerStepsPerModel=sum(len(r['models']['sighting']) for r in history),
             parameterCount=sum(p.numel() for p in models['sighting'].parameters())))
        del episodes,targets
        checkpoints={}
        for name,model in models.items():
            model.eval();path=output/(name+'.pt')
            torch.save(dict(state=model.state_dict(),memorySize=model.memory_size,mode=name,sourcePlanSha256=sha(args.plan)),path)
            checkpoints[name]=dict(path=str(path.relative_to(ROOT)),sha256=sha(path),stateDigest=state_digest(model))

        for split in ('validation','test'):
            episodes,targets=collect(split);rows=[];archive={}
            with torch.no_grad():
                for i,(episode,target) in enumerate(zip(episodes,targets)):
                    check();row=dict(seed=episode.seed,white=episode.side)
                    for name,model in models.items():
                        p=private_batch(model,[episode],use_sightings=name=='sighting').softmax(-1).numpy()
                        archive[f'p{i}_{name}']=p;row[name]=game_metrics(p,target)
                    row['prior']=game_metrics(np.broadcast_to(prior,(*target['labels'].shape,7)),target);rows.append(row)
            summaries[split]=summarize(rows,plan['validityGate'])
            with (output/(split+'-predictions.npz')).open('xb') as handle:np.savez_compressed(handle,**archive)
            save(output/(split+'-metrics.json'),dict(metrics=summaries[split],games=rows,checkpoints=checkpoints))
            del episodes,targets,archive;record(split+' evaluated once')
        verify()
        for name,model in models.items():assert state_digest(model)==checkpoints[name]['stateDigest']
        save(output/'gate.json',dict(passed=all(r['passed'] for r in summaries.values()),executionComplete=True,
             planSha256=sha(args.plan),checkpoints=checkpoints,splits=summaries,playingPolicyUnchanged=True,
             newPlayingCheckpoint=False,strengthEvidence=False,elapsedSeconds=time.monotonic()-started,
             peakRssBytes=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
             limitation='Marginal hidden-square prediction only; no joint board sampling, opponent memory reconstruction, search or strength claim.'))
        record('completed; standalone predictive mechanism only')
    except BaseException as error:
        if not (output/'gate.json').exists():save(output/'gate.json',dict(passed=False,executionComplete=False,error=repr(error),partialSplits=summaries,noReroll=True))
        raise


if __name__=='__main__':main()

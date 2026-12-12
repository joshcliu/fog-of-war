"""Equal-work comparison of narrow versus broader private root training data."""
import argparse
from collections import defaultdict
from datetime import datetime,timezone
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
import numpy as np
import torch
from benchmarks.compute_slot import compute_slot
from benchmarks.root_weighting.marginal_fit_v2 import read,save,sha,setup,load,batch,evaluate,gates
from research.selfplay.root_marginal_v2 import RootMarginalScorer,marginal_loss

FIELDS=('hiddenBrier','occupiedBrier','emptyBrier','presentPlacementNll')


def sampling_groups(games):
    groups=defaultdict(list)
    for i,(r,_) in enumerate(games):
        if r['contexts']:groups[r['group']].append(i)
    return [groups[k] for k in sorted(groups)]


def sample(games,groups,rng,size):
    result=[]
    for _ in range(size):
        members=groups[int(rng.integers(len(groups)))];g=members[int(rng.integers(len(members)))]
        result.append((g,int(rng.integers(games[g][0]['contexts'])),1.))
    return result


def state_hash(model):
    h=hashlib.sha256()
    for key,value in model.state_dict().items():h.update(key.encode());h.update(value.numpy().tobytes())
    return h.hexdigest()


def fit(plan,spec):
    if hasattr(os,'sched_setaffinity'):os.sched_setaffinity(0,spec['cpus'])
    setup();torch.manual_seed(spec['seed']);rng=np.random.default_rng(spec['seed'])
    out=ROOT/plan['output']/spec['name'];out.mkdir(exist_ok=False);start=time.monotonic()
    try:
        games=load(plan['dataset'],'fit',spec['encoder'])
        if spec['arm']=='narrow':games=[(r,a) for r,a in games if r['narrowFit']]
        assert len(games)==(68 if spec['arm']=='narrow' else 463)
        groups=sampling_groups(games);model=RootMarginalScorer();initial=state_hash(model)
        config=plan['fit'];optimizer=torch.optim.AdamW(model.parameters(),lr=config['learningRate'],weight_decay=config['weightDecay'])
        seen=set();draw_hash=hashlib.sha256();block_loss=0.
        for step in range(1,config['steps']+1):
            indices=sample(games,groups,rng,config['batchContexts'])
            for g,i,_ in indices:
                seen.add((g,i));draw_hash.update(f'{games[g][0]["id"]}:{i}\n'.encode())
            inputs,labels,_=batch(games,indices,spec['encoder'])
            optimizer.zero_grad(set_to_none=True)
            loss=marginal_loss(model(*inputs),inputs[2],*labels).mean()
            assert torch.isfinite(loss);loss.backward()
            assert all(p.grad is not None and torch.isfinite(p.grad).all() for p in model.parameters())
            norm=torch.nn.utils.clip_grad_norm_(model.parameters(),config['gradientCap']);assert torch.isfinite(norm)
            optimizer.step();block_loss+=float(loss.detach())
            if step%128==0:
                save(out/('step-%05d.json'%step),dict(step=step,meanTrainingLoss=block_loss/128,uniqueContexts=len(seen),seconds=time.monotonic()-start));block_loss=0.
        path=out/'final.pt'
        with path.open('xb') as f:torch.save(dict(state=model.state_dict(),seed=spec['seed'],encoder=spec['encoder'],arm=spec['arm'],steps=config['steps']),f)
        save(out/'fit-complete.json',dict(checkpointSha256=sha(path),initialStateSha256=initial,steps=config['steps'],contextsDrawn=config['steps']*config['batchContexts'],uniqueContexts=len(seen),drawSha256=draw_hash.hexdigest(),games=len(games),activeGroups=len(groups),cpus=sorted(os.sched_getaffinity(0)) if hasattr(os,'sched_getaffinity') else None))
        save(out/'terminal.json',dict(failed=False,seconds=time.monotonic()-start))
    except BaseException as error:save(out/'failure.json',dict(error=repr(error)));raise


def score(dataset,predictions,encoder,bootstrap_seed):
    """Aggregate consumed development only; no missing fit raw controls invented."""
    records=[r for r in read(ROOT/dataset) if r['split']=='development']
    lookup={r['id']:r for r in predictions};assert set(lookup)=={r['id'] for r in records}
    arms=('uniform','structure','raw','marginal');groups={field:defaultdict(list) for field in FIELDS};counts=defaultdict(int)
    for r in records:
        prediction=lookup[r['id']];assert sha(ROOT/prediction['path'])==prediction['sha256']
        with np.load(ROOT/r['path'],allow_pickle=False) as a,np.load(ROOT/prediction['path'],allow_pickle=False) as b:
            per_game={field:{arm:[] for arm in arms} for field in FIELDS}
            assert r['rawControlAvailable'] and b['weights'].shape==a['valid'].shape
            for i in range(r['contexts']):
                valid=a['valid'][i];tokens=a['tokens'][i,valid];target=a['target'][i];hidden=a['hidden'][i]
                present=(tokens==target).all(1);onehot=np.eye(7)[tokens]
                assert (b['weights'][i,~valid]==0).all()
                for arm in arms:
                    alpha=b['weights'][i,valid] if arm=='marginal' else a[(encoder if arm=='raw' else arm)+'-baseline'][i,valid]
                    assert np.isfinite(alpha).all() and (alpha>0).all() and abs(float(alpha.sum())-1)<1e-6
                    if arm=='marginal':assert (alpha>=.5/len(alpha)-1e-7).all()
                    probabilities=np.einsum('r,rsc->sc',alpha,onehot,optimize=False)
                    error=((probabilities-np.eye(7)[target])**2).sum(1)
                    for field,mask in [('hiddenBrier',hidden),('occupiedBrier',hidden&(target>0)),('emptyBrier',hidden&(target==0))]:
                        if mask.any():per_game[field][arm].append(float(error[mask].mean()))
                    if present.any():per_game['presentPlacementNll'][arm].append(float(-np.log(alpha[present].sum())))
            for field,values in per_game.items():
                if values['uniform']:
                    counts[field]+=len(values['uniform']);groups[field][r['group']].append({arm:float(np.mean(x)) for arm,x in values.items()})
    values={};paired={}
    for field,group_data in groups.items():
        names=sorted(group_data)
        arrays={arm:np.asarray([np.mean([game[arm] for game in group_data[name]]) for name in names]) for arm in arms}
        draws=np.random.default_rng(bootstrap_seed).integers(0,len(names),(10000,len(names)))
        values[field]=dict(groups=len(names),contexts=counts[field],means={arm:float(x.mean()) for arm,x in arrays.items()},
            gains={base:dict(mean=float((arrays[base]-arrays['marginal']).mean()),paired95=np.quantile((arrays[base]-arrays['marginal'])[draws].mean(1),[.025,.975]).tolist()) for base in arms[:-1]})
        paired[field]=dict(groups=names,values={arm:x.tolist() for arm,x in arrays.items()})
    return dict(development=values),paired


def compare(narrow,broad,bootstrap_seed):
    results={};checks={}
    for field in FIELDS:
        assert narrow[field]['groups']==broad[field]['groups']
        delta=np.asarray(narrow[field]['values']['marginal'])-np.asarray(broad[field]['values']['marginal'])
        draws=np.random.default_rng(bootstrap_seed).integers(0,len(delta),(10000,len(delta)))
        results[field]=dict(gain=float(delta.mean()),paired95=np.quantile(delta[draws].mean(1),[.025,.975]).tolist())
        checks[field+'NoWorseVsNarrow']=results[field]['gain']>=0
    checks['positiveHiddenIntervalVsNarrow']=results['hiddenBrier']['paired95'][0]>0
    return dict(passed=all(checks.values()),checks=checks,results=results)


def study(plan,path):
    out=ROOT/plan['output'];out.mkdir(exist_ok=False);start=time.monotonic();children=[];logs=[]
    def progress(stage,**kwargs):
        temporary=out/'progress.new';temporary.write_text(__import__('json').dumps(dict(stage=stage,checkedAt=datetime.now(timezone.utc).isoformat(),**kwargs)));temporary.replace(out/'progress.json')
    try:
        with compute_slot(plan['id']):
            for name,digest in plan['hashes'].items():assert sha(ROOT/name)==digest,name
            assert read(ROOT/plan['qualification'])['passed']
            save(out/'protocol.json',plan);save(out/'inputs-before.json',plan['hashes']);setup()
            from benchmarks.root_weighting.marginal_foundation_v3 import mechanics
            save(out/'linux-preflight.json',mechanics(plan['qualificationSeed']))
            cpus=[c for s in plan['fits'] for c in s['cpus']]
            assert len(cpus)==len(set(cpus)) and set(cpus)<=os.sched_getaffinity(0)
            save(out/'hardware.json',dict(cpus=cpus,loadAverage=os.getloadavg(),torch=torch.__version__,gpuUsed=False))
            for spec in plan['fits']:
                log=(out/(spec['name']+'.log')).open('xb');logs.append(log)
                child=subprocess.Popen([sys.executable,'-B',plan['runner'],'--plan',str(path),'--fit',spec['name']],cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
                children.append((spec,child))
            progress('training',workers=[dict(name=s['name'],pid=c.pid,cpus=s['cpus']) for s,c in children])
            while any(c.poll() is None for _,c in children):
                if any(c.returncode not in (None,0) for _,c in children):raise RuntimeError('A fixed fit failed')
                if time.monotonic()-start>plan['wallSeconds']-60:raise TimeoutError('Scale study wall budget')
                time.sleep(1)
            assert all(c.returncode==0 for _,c in children)
            sealed={s['name']:sha(out/s['name']/'final.pt') for s,_ in children};save(out/'fits-sealed.json',sealed)
            for seed in {s['seed'] for s in plan['fits']}:
                initials={read(out/s['name']/'fit-complete.json')['initialStateSha256'] for s in plan['fits'] if s['seed']==seed};assert len(initials)==1
            progress('evaluation');all_gates={};group_values={}
            for spec in plan['fits']:
                folder=out/spec['name'];payload=torch.load(folder/'final.pt',map_location='cpu',weights_only=True)
                assert (payload['seed'],payload['arm'],payload['encoder'],payload['steps'])==(spec['seed'],spec['arm'],spec['encoder'],plan['fit']['steps'])
                model=RootMarginalScorer();model.load_state_dict(payload['state'])
                games=load(plan['dataset'],'development',spec['encoder']);output=folder/'evaluation';output.mkdir()
                predictions=evaluate(model,games,spec['encoder'],output);save(output/'predictions.json',predictions)
                metrics,paired=score(plan['dataset'],predictions,spec['encoder'],plan['bootstrapSeed'])
                save(output/'metrics.json',metrics);save(output/'group-values.json',paired)
                all_gates[spec['name']]=gates(metrics);save(output/'gate.json',all_gates[spec['name']]);group_values[spec['name']]=paired
                assert sha(folder/'final.pt')==sealed[spec['name']]
            comparisons={}
            for seed in sorted({s['seed'] for s in plan['fits']}):
                comparisons[str(seed)]=compare(group_values['narrow-'+str(seed)],group_values['broad-'+str(seed)],plan['bootstrapSeed'])
            passed=all(all_gates['broad-'+str(seed)]['passed'] and comparisons[str(seed)]['passed'] for seed in {s['seed'] for s in plan['fits']})
            for name,digest in plan['hashes'].items():assert sha(ROOT/name)==digest,name
            save(out/'inputs-after.json',plan['hashes']);save(out/'gate.json',dict(passed=passed,fits=all_gates,comparisons=comparisons,developmentOnly=True,automaticGames=False,strengthEvidence=False))
            progress('completed');save(out/'terminal.json',dict(failed=False,seconds=time.monotonic()-start,completedAt=datetime.now(timezone.utc).isoformat()))
    except BaseException as error:save(out/'failure.json',dict(error=repr(error)));progress('failed');raise
    finally:
        for _,c in children:
            if c.poll() is None:c.terminate()
        for _,c in children:
            try:c.wait(timeout=5)
            except subprocess.TimeoutExpired:c.kill();c.wait()
        for log in logs:log.close()


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);p.add_argument('--fit');a=p.parse_args();plan=read(a.plan)
    if a.fit:fit(plan,next(s for s in plan['fits'] if s['name']==a.fit))
    else:study(plan,a.plan)


if __name__=='__main__':main()

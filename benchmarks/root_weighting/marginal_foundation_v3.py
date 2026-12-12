"""Qualify the marginal root head and export consumed development evidence."""
import argparse
from collections import Counter
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import signal
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
import numpy as np
import torch
from benchmarks.compute_slot import compute_slot
from benchmarks.joint_belief.fit import setup
from benchmarks.inventory_learning.spatial_data import make_model,modes
from benchmarks.inventory_learning.data import export_private
from benchmarks.submission_analysis.root_likelihood_diagnostic import private_replay
from research.selfplay.root_marginal_v2 import RootMarginalScorer,root_weights,marginal_loss


def read(path):return json.loads(Path(path).read_text())
def sha(path):
    with Path(path).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def save(path,value):
    with Path(path).open('x') as f:json.dump(value,f,indent=2,allow_nan=False);f.write('\n')


def mechanics(seed):
    torch.manual_seed(seed)
    model=RootMarginalScorer().double()
    assert sum(p.numel() for p in model.parameters())==38529
    h=torch.randn(2,64,dtype=torch.double);z=torch.randn(2,64,16,dtype=torch.double)
    tokens=torch.randint(0,7,(2,4,64));tokens[:,1]=tokens[:,0]
    valid=torch.tensor([[True,True,True,False],[True,True,True,True]])
    multiplicity=torch.tensor([[2,2,1,1],[2,2,1,1]])
    with torch.no_grad():
        base=model(h,z,tokens,multiplicity,valid)
        for b,n in enumerate((3,4)):
            expected=.5/n+.5/(n-1)/multiplicity[b,:n].numpy()
            assert np.max(np.abs(base[b,:n].numpy()-expected))<1e-12
        model.output.weight.normal_(std=.1)
        result=model(h,z,tokens,multiplicity,valid)
        permutation=torch.tensor([3,1,0,2])
        changed=model(h,z,tokens[:,permutation],multiplicity[:,permutation],valid[:,permutation])
        assert torch.max(torch.abs(changed-result[:,permutation]))<1e-12
        padded=tokens.clone();padded[~valid]=6
        assert torch.equal(model(h,z,padded,multiplicity,valid),result)
        assert torch.equal(result[:,0],result[:,1])
        assert torch.all(result[~valid]==0) and torch.all(result[valid]>0)
    target=torch.randint(0,7,(2,64));hidden=torch.ones((2,64),dtype=torch.bool)
    score=torch.tensor([[.2,-.3,.1,.8],[.7,.1,-.5,.3]],dtype=torch.double,requires_grad=True)
    def loss(s):return marginal_loss(root_weights(s,multiplicity,valid),tokens,target,hidden).sum()
    loss(score).backward();analytic=score.grad.detach().clone();maximum=0.
    for b,r in np.ndindex(2,4):
        plus=score.detach().clone();minus=plus.clone();plus[b,r]+=1e-5;minus[b,r]-=1e-5
        numeric=(loss(plus)-loss(minus))/2e-5
        maximum=max(maximum,abs(float(numeric)-float(analytic[b,r])))
    assert maximum<1e-8
    # Same total inventory, but neither target is among the two candidate boards.
    roots=torch.zeros((2,2,64),dtype=torch.long);roots[:,:,63]=6
    roots[:,0,[0,1,5]]=1;roots[:,1,[2,3,5]]=1
    targets=torch.zeros((2,64),dtype=torch.long);targets[:,63]=6
    targets[0,[0,1,4]]=1;targets[1,[2,3,4]]=1
    assert not any(torch.equal(t,r) for t,rs in zip(targets,roots) for r in rs)
    mask=torch.zeros((2,64),dtype=torch.bool);mask[:,:6]=True
    history=torch.zeros((2,64));history[:,0]=torch.tensor([-1.,1.])
    spatial=torch.zeros((2,64,16));counts=torch.ones((2,2),dtype=torch.long);v=torch.ones((2,2),dtype=torch.bool)
    learner=RootMarginalScorer();optim=torch.optim.Adam(learner.parameters(),lr=.01)
    initial=float(marginal_loss(learner(history,spatial,roots,counts,v),roots,targets,mask).mean().detach())
    for _ in range(120):
        optim.zero_grad(set_to_none=True)
        objective=marginal_loss(learner(history,spatial,roots,counts,v),roots,targets,mask).mean()
        objective.backward();assert all(p.grad is not None and torch.isfinite(p.grad).all() for p in learner.parameters())
        torch.nn.utils.clip_grad_norm_(learner.parameters(),1.);optim.step()
    final=float(marginal_loss(learner(history,spatial,roots,counts,v),roots,targets,mask).mean().detach())
    assert final<initial*.8
    return dict(passed=True,parameters=38529,zeroHeadStructureParity=True,permutationAndPaddingParity=True,
                duplicateMassParity=True,maximumGradientError=maximum,syntheticAbsentTargetLoss=[initial,final],
                syntheticSteps=120,productionWeightsTrained=False)


@torch.no_grad()
def export(plan,out):
    models={}
    for spec in plan['encoders']:
        payload=torch.load(ROOT/spec['checkpoint'],map_location='cpu',weights_only=True)
        assert (payload['arm'],payload['seed'],payload['epoch'])==('raw',spec['seed'],24)
        assert payload['modes']==modes('raw')
        model=make_model('raw').eval();model.load_state_dict(payload['state'],strict=True)
        models[spec['name']]=model
    split_groups={};identities=set();replay_hashes=set();records=[];redactions=0
    for cohort in plan['cohorts']:
        folder=ROOT/cohort['evaluation'];spec=read(folder/'protocol.json');games=read(folder/'games.json')
        audit=read(ROOT/cohort['audit']);assert audit[cohort['auditPassField']]
        locations={read(ROOT/f/'summary.json')['id']:ROOT/f for f in spec['gameFolders']}
        groups=set()
        with np.load(folder/'predictions.npz',allow_pickle=False) as arrays:
            for g in games:
                assert g['id'] not in identities;identities.add(g['id'])
                groups.add(g['group']);where=locations[g['id']];digest=sha(where/'replay.json')
                assert digest not in replay_hashes;replay_hashes.add(digest)
                replay=read(where/'replay.json')
                private=export_private(private_replay(replay,g['side']),g['side'])
                full=export_private(replay,g['side'])
                assert all(np.array_equal(private[k],full[k]) for k in private);redactions+=1
                selected=[r for r in g['decisions'] if r.get('eligible')]
                # Keep zero-context games in the split ledger; they contribute no samples.
                plies=np.asarray([r['ply'] for r in selected],dtype=np.int64)
                assert all(p in private['decisions'] for p in plies)
                n=len(selected);width=max((r['roots'] for r in selected),default=0)
                data=dict(tokens=np.zeros((n,width,64),dtype=np.uint8),valid=np.zeros((n,width),dtype=np.bool_),
                    multiplicity=np.ones((n,width),dtype=np.int64),plies=plies,hidden=np.zeros((n,64),dtype=np.bool_))
                # Only input arrays and private encodings are constructed here.
                for i,r in enumerate(selected):
                    key=r['rawKey'];t=arrays[key+'-tokens'];nroots=len(t);counts=Counter(x.tobytes() for x in t)
                    data['tokens'][i,:nroots]=t;data['valid'][i,:nroots]=True
                    data['multiplicity'][i,:nroots]=[counts[x.tobytes()] for x in t]
                    data['hidden'][i]=~private['features'][r['ply'],12].ravel()
                    assert np.array_equal(data['hidden'][i],arrays[key+'-hidden'])
                f=torch.tensor(private['features'][:,None],dtype=torch.float32)
                for name,model in models.items():
                    h,z=model.sequence(f)
                    middle=int(plies[len(plies)//2]) if len(plies) else len(f)//2;ph,pz=model.sequence(f[:middle+1])
                    assert torch.equal(h[middle],ph[-1]) and torch.equal(z[middle],pz[-1])
                    data[name+'-history']=h[plies,0].numpy();data[name+'-spatial']=z[plies,0].numpy()
                inputs={k:hashlib.sha256(v.tobytes()).hexdigest() for k,v in data.items()}
                # Referee-derived training labels are added only after inputs seal.
                data['target']=np.stack([arrays[r['rawKey']+'-target'] for r in selected]) if selected else np.zeros((0,64),dtype=np.int64)
                for name in ('uniform','structure',*models):
                    data[name+'-baseline']=np.zeros((n,width),dtype=np.float64)
                    for i,r in enumerate(selected):data[name+'-baseline'][i,:r['roots']]=arrays[r['rawKey']+'-'+name+'-weights']
                for k,digest in inputs.items():assert hashlib.sha256(data[k].tobytes()).hexdigest()==digest
                destination=out/(cohort['split']+'-'+g['id']+'.npz')
                with destination.open('xb') as handle:np.savez_compressed(handle,**data)
                records.append(dict(id=g['id'],group=g['group'],side=g['side'],opponent=g['opponent'],
                    split=cohort['split'],contexts=n,roots=int(data['valid'].sum()),sourceReplaySha256=sha(where/'replay.json'),
                    path=str(destination.relative_to(ROOT)),sha256=sha(destination),inputArrays=inputs,
                    representedTargets=sum(r['actualPlacementPresent'] for r in selected),zeroContextReason=None if n else 'no predeclared eligible private context'))
        split_groups[cohort['split']]=groups
    assert len(split_groups)==2 and not set.intersection(*split_groups.values())
    for split,groups in split_groups.items():
        members=[r for r in records if r['split']==split]
        assert len(members)==72 and len(groups)==36
        for group in groups:assert {r['side'] for r in members if r['group']==group}=={'white','black'}
    save(out/'dataset.json',records)
    return dict(passed=True,games=len(records),redactedPrivateExports=redactions,
        temporalPrefixChecks=redactions*len(models),modelInputsSealedBeforeLabels=True,
        zeroContextGames=[r['id'] for r in records if not r['contexts']],
        groupsDisjoint=True,colorsPaired=True,testGames=0,developmentOnly=True,
        splits={s:dict(games=sum(r['split']==s for r in records),pairs=len(gs),
            contexts=sum(r['contexts'] for r in records if r['split']==s),
            roots=sum(r['roots'] for r in records if r['split']==s)) for s,gs in split_groups.items()},
        datasetSha256=sha(out/'dataset.json'))


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);a=p.parse_args()
    plan=read(a.plan);out=ROOT/plan['output'];out.mkdir(exist_ok=False);started=time.monotonic()
    def timeout(*_):raise TimeoutError('Marginal root foundation wall limit')
    signal.signal(signal.SIGALRM,timeout);signal.alarm(plan['wallSeconds'])
    try:
        with compute_slot(plan['id']):
            for path,digest in plan['hashes'].items():assert sha(ROOT/path)==digest,path
            setup();save(out/'protocol.json',plan)
            contract=dict(passed=True,cases=[dict(seed=s,**mechanics(s)) for s in plan['mechanicsSeeds']]);save(out/'mechanics.json',contract)
            dataset=export(plan,out);save(out/'dataset-review.json',dataset)
            for path,digest in plan['hashes'].items():assert sha(ROOT/path)==digest,path
            result=dict(passed=True,mechanics=contract,data=dataset,sourcePins=len(plan['hashes']),
                checkedAt=datetime.now(timezone.utc).isoformat(),seconds=time.monotonic()-started,
                trainedPlayingModel=False,newMoves=False,strengthEvidence=False,defaultChanged=False)
            save(out/'review.json',result);print(json.dumps(result,indent=2))
    except BaseException as error:
        save(out/'failure.json',dict(error=repr(error)));raise
    finally:signal.alarm(0)


if __name__=='__main__':main()

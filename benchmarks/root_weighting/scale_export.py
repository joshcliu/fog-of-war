"""Freeze broader authentic search-root data; labels enter after private inputs.

No raw density scoring or fitting occurs here. Existing consumed development
arrays retain their frozen raw controls. Additional fit data has no raw control.
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
from pathlib import Path
import signal
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
import numpy as np
import torch
import referee
from benchmarks.compute_slot import compute_slot
from benchmarks.root_weighting.marginal_fit_v2 import read,save,sha,setup
from benchmarks.inventory_learning.spatial_data import make_model,modes
from benchmarks.inventory_learning.data import export_private
from benchmarks.submission_analysis.root_likelihood_diagnostic import private_replay
from benchmarks.submission_analysis.root_prior_interface import placement


def array_hash(a):return hashlib.sha256(a.tobytes()).hexdigest()


@torch.no_grad()
def export(plan,out):
    assert read(ROOT/plan['inventoryReview'])['passed']
    inventory=read(ROOT/plan['inventory'])
    accepted=[r for r in inventory if r['eligibleForFutureFit'] or r['role']=='development']
    assert len(accepted)==535
    cache={r['id']:r for r in read(ROOT/plan['recentDataset'])}
    models={}
    for spec in plan['encoders']:
        payload=torch.load(ROOT/spec['checkpoint'],map_location='cpu',weights_only=True)
        assert (payload['arm'],payload['seed'],payload['epoch'])==('raw',spec['seed'],24)
        assert payload['modes']==modes('raw')
        model=make_model('raw').eval();model.load_state_dict(payload['state'],strict=True)
        models[spec['name']]=model
    records=[];prefix_checks=redactions=roots_checked=0
    for number,r in enumerate(accepted):
        name=r['id'].replace(':','--');split='development' if r['role']=='development' else 'fit'
        entry=dict(id=name,group=r['connectedGroup'],side=r['side'],opponent=r['opponent'],split=split,
                   narrowFit=r['role']=='fit',sourceId=r['id'],sourceReplaySha256=r['replaySha256'],
                   priorTimingFailure=r['timingViolation'],priorEvidenceConsumed=True)
        if r['format']=='candidate':
            prior=cache[r['id'].split(':',1)[1]]
            assert prior['sourceReplaySha256']==r['replaySha256'] and sha(ROOT/prior['path'])==prior['sha256']
            with np.load(ROOT/prior['path'],allow_pickle=False) as a:
                assert a['plies'].tolist()==r['eligiblePlies']
                for k,digest in prior['inputArrays'].items():assert array_hash(a[k])==digest
            for key in ('path','sha256','contexts','roots','inputArrays','representedTargets','zeroContextReason'):
                entry[key]=prior[key]
            entry['rawControlAvailable']=True
        else:
            assert sha(ROOT/r['replay'])==r['replaySha256'] and sha(ROOT/r['telemetry'])==r['telemetrySha256']
            replay=read(ROOT/r['replay']);side=r['side'];actor=side=='white'
            private=export_private(private_replay(replay,side),side)
            full=export_private(replay,side)
            assert all(np.array_equal(private[k],full[k]) for k in private);redactions+=1
            rows={row['ply']:row for row in map(__import__('json').loads,(ROOT/r['telemetry']).read_text().splitlines())}
            plies=np.asarray(r['eligiblePlies'],dtype=np.int64);n=len(plies)
            width=max((len(rows[int(p)]['searchedBoards']) for p in plies),default=0)
            arrays=dict(plies=plies,tokens=np.zeros((n,width,64),dtype=np.uint8),valid=np.zeros((n,width),dtype=bool),
                        multiplicity=np.ones((n,width),dtype=np.int64),hidden=np.zeros((n,64),dtype=bool),
                        **{'uniform-baseline':np.zeros((n,width)), 'structure-baseline':np.zeros((n,width))})
            for i,p in enumerate(plies):
                row=rows[int(p)];assert row['currentEndpoint'] and row['stateUnchanged']
                boards=[referee.FowBoard(fen) for fen in row['searchedBoards']]
                assert all(b.turn==actor and referee.observation(b,actor)==replay['frames'][p][side] for b in boards)
                tokens=np.stack([placement(b,actor) for b in boards]).astype(np.uint8)
                counts=Counter(t.tobytes() for t in tokens);nr=len(tokens);assert nr<=32 and len(counts)>1
                arrays['tokens'][i,:nr]=tokens;arrays['valid'][i,:nr]=True
                arrays['multiplicity'][i,:nr]=[counts[t.tobytes()] for t in tokens]
                arrays['hidden'][i]=~private['features'][p,12].ravel()
                arrays['uniform-baseline'][i,:nr]=1/nr
                arrays['structure-baseline'][i,:nr]=.5/nr+.5/len(counts)/arrays['multiplicity'][i,:nr]
                roots_checked+=nr
            f=torch.tensor(private['features'][:,None],dtype=torch.float32)
            for name_model,model in models.items():
                h,z=model.sequence(f)
                middle=int(plies[len(plies)//2]) if n else len(f)//2
                ph,pz=model.sequence(f[:middle+1]);assert torch.equal(h[middle],ph[-1]) and torch.equal(z[middle],pz[-1])
                arrays[name_model+'-history']=h[plies,0].numpy();arrays[name_model+'-spatial']=z[plies,0].numpy()
                prefix_checks+=1
            inputs={k:array_hash(v) for k,v in arrays.items()}
            # Referee truth is used only for the label, after every input seals.
            target=[];board=referee.FowBoard();wanted=set(plies.tolist())
            for p,frame in enumerate(replay['frames']):
                if p:board.push_uci(frame['move'])
                if p not in wanted:continue
                label=np.zeros(64,dtype=np.uint8)
                for square,symbol in enumerate(frame['board']):
                    if symbol.isalpha() and symbol.isupper()!=actor:
                        label[square if actor else square^56]=' pnbrqk'.index(symbol.lower())
                assert np.array_equal(label,placement(board,actor));target.append(label)
            arrays['target']=np.stack(target) if target else np.zeros((0,64),dtype=np.uint8)
            assert all(array_hash(arrays[k])==v for k,v in inputs.items())
            path=out/(name+'.npz')
            with path.open('xb') as f:np.savez_compressed(f,**arrays)
            entry.update(path=str(path.relative_to(ROOT)),sha256=sha(path),contexts=n,roots=int(arrays['valid'].sum()),
                         inputArrays=inputs,representedTargets=sum(bool(np.any(np.all(arrays['tokens'][i,arrays['valid'][i]]==arrays['target'][i],axis=1))) for i in range(n)),
                         zeroContextReason=None if n else 'no predeclared eligible context',rawControlAvailable=False)
        records.append(entry)
        if (number+1)%50==0:print(f'Exported {number+1}/{len(accepted)} games',flush=True)
    fit_groups={r['group'] for r in records if r['split']=='fit'}
    dev_groups={r['group'] for r in records if r['split']=='development'}
    assert not fit_groups&dev_groups and len(dev_groups)==35 and len(fit_groups)==232
    assert sum(r['contexts'] for r in records if r['split']=='fit')==14177
    assert sum(r['contexts'] for r in records if r['narrowFit'])==2212
    save(out/'dataset.json',records)
    return dict(passed=True,exportedAdditionalGames=redactions,temporalPrefixChecks=prefix_checks,
                additionalEligibleRootsChecked=roots_checked,fitGames=463,narrowFitGames=68,developmentGames=72,
                fitGroups=len(fit_groups),developmentGroups=len(dev_groups),fitContexts=14177,narrowContexts=2212,
                developmentContexts=2404,allConsumedData=True,developmentIsFresh=False,rawScoringPerformed=False,
                rawControlAbsentFromAdditionalFit=True,datasetSha256=sha(out/'dataset.json'))


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);a=p.parse_args();plan=read(a.plan)
    out=ROOT/plan['output'];out.mkdir(exist_ok=False);start=time.monotonic()
    def timeout(*_):raise TimeoutError('Root scale export wall limit')
    signal.signal(signal.SIGALRM,timeout);signal.alarm(plan['wallSeconds'])
    try:
        with compute_slot(plan['id']):
            for n,d in plan['hashes'].items():assert sha(ROOT/n)==d,n
            setup();save(out/'protocol.json',plan);result=export(plan,out)
            for n,d in plan['hashes'].items():assert sha(ROOT/n)==d,n
            result.update(checkedAt=datetime.now(timezone.utc).isoformat(),seconds=time.monotonic()-start,sourcePins=len(plan['hashes']))
            save(out/'review.json',result);print(__import__('json').dumps(result,indent=2))
    except BaseException as e:save(out/'failure.json',dict(error=repr(e)));raise
    finally:signal.alarm(0)


if __name__=='__main__':main()

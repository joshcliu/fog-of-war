"""Qualify fixed trained raw-model densities, without adding generated worlds."""
import argparse
from copy import deepcopy
from datetime import datetime, timezone
import json
from pathlib import Path
import signal
import subprocess
import sys
import time
import traceback
import warnings

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
import numpy as np
import torch
from benchmarks.compute_slot import compute_slot
from benchmarks.belief_runtime.budget_qualification import sha,save,state,same_state,copy_facts,CountClock
from benchmarks.inventory_learning.data import facts_from_private
from benchmarks.inventory_learning.spatial_data import make_model,modes
from benchmarks.joint_belief.fit import setup
from research.belief_runtime import ScoringDeadline,PrivateInventory
from research.belief_runtime_raw import RawMasks,PlacementScorer
from research.selfplay.joint_belief import Constraints
from research.selfplay.inventory_decoder import InventoryConstraints


def qualify(spec,plan,output):
    payload=torch.load(ROOT/spec['checkpoint'],map_location='cpu',weights_only=True)
    assert (payload['arm'],payload['seed'],payload['epoch'])==('raw',spec['seed'],24)
    assert payload['modes']==modes('raw')
    model=make_model('raw').eval();model.load_state_dict(payload['state'],strict=True)
    selected={k:v.detach().numpy().copy() for k,v in payload['state'].items() if k in PlacementScorer.shapes}
    removed=set(payload['state'])-set(selected)
    assert removed==set(plan['omittedDisabledParameters'])
    archive=output/(spec['name']+'.npz')
    with archive.open('xb') as f:np.savez(f,**selected)
    scorer=PlacementScorer.load(archive)
    subprocess.run([sys.executable,'-c','import sys; from research.belief_runtime_raw import PlacementScorer; PlacementScorer.load(sys.argv[1]); assert "torch" not in sys.modules',str(archive)],cwd=ROOT,check=True,timeout=30)
    maximum={'hidden':0.,'spatial':0.,'single':0.,'batch':0.};contexts=[];observations=decisions=mask_values=0
    for row in plan['streams']:
        with np.load(ROOT/row['path'],allow_pickle=False) as source:data={k:source[k] for k in source.files}
        features=torch.tensor(data['features'],dtype=torch.float32)
        targets=torch.from_numpy(data['targets']);times=data['decisions'];facts=facts_from_private(data,row['side'])
        with torch.no_grad():
            h,z=model.sequence(features[:,None])
            raw=Constraints.from_private(features[times],[f.enemy_total for f in facts])
            expected=model.log_prob(h[times,0],z[times,0],targets,raw,use_budget=False).numpy()
            expected_masks=raw.masks(targets).numpy()
        scorer.reset();indices={int(ply):i for i,ply in enumerate(times)}
        for ply,feature in enumerate(data['features']):
            scorer.observe(feature);observations+=1
            maximum['hidden']=max(maximum['hidden'],float(np.abs(scorer.hidden[0]-h[ply,0].numpy()).max()))
            maximum['spatial']=max(maximum['spatial'],float(np.abs(scorer.spatial-z[ply,0].numpy()).max()))
            if ply not in indices:continue
            i=indices[ply];fact=copy_facts(facts[i]);tokens=data['targets'][i:i+1]
            mask=RawMasks(feature,fact).masks(tokens)
            assert np.array_equal(mask[0],expected_masks[i]);mask_values+=mask.size
            value=scorer.score(tokens,fact)[0]
            maximum['single']=max(maximum['single'],abs(float(value)-float(expected[i])));decisions+=1
            if i==len(times)//2:contexts.append((deepcopy(scorer),fact,features[ply],h[ply,0],z[ply,0],facts[i]))
    generator=torch.Generator().manual_seed(plan['seed']);timings=[];interruptions=0
    for scorer,fact,feature,h,z,torch_fact in contexts:
        n=plan['candidateBatch'];f=feature[None].expand(n,-1,-1,-1);hh=h[None].expand(n,-1);zz=z[None].expand(n,-1,-1)
        with torch.no_grad():
            # Fixture placements obey typed inventory; their density is scored
            # under the raw model's original masks, not generation-time masks.
            constrained=InventoryConstraints(f,[torch_fact]*n)
            tokens,_=model.sample(hh,zz,constrained,use_budget=False,generator=generator)
            raw=Constraints.from_private(f,[fact.enemy_total]*n)
            reference=model.log_prob(hh,zz,tokens,raw,use_budget=False).numpy()
        values=tokens.numpy();mask=RawMasks(scorer.features,fact).masks(values)
        assert np.array_equal(mask,raw.masks(tokens).numpy());mask_values+=mask.size
        observed=scorer.score(values,fact)
        maximum['batch']=max(maximum['batch'],float(np.abs(observed-reference).max()))
        assert np.max(np.abs(scorer.score(values[::-1].copy(),fact)[::-1]-observed))<=plan['scoreTolerance']
        assert abs(scorer.score(values[:1],fact)[0]-observed[0])<=plan['scoreTolerance']
        for _ in range(plan['timingRepeats']):
            started=time.perf_counter();scorer.score(values,fact);timings.append(time.perf_counter()-started)
        before=state(scorer)
        for cutoff in (1,32,66,100,130):
            try:scorer.score(values,fact,deadline=1.,clock=CountClock(cutoff))
            except ScoringDeadline:interruptions+=1
            else:raise AssertionError('Score crossed deadline')
            assert same_state(before,state(scorer))
        for cutoff in (1,2,3,4):
            try:scorer.observe(feature.numpy(),deadline=1.,clock=CountClock(cutoff))
            except ScoringDeadline:interruptions+=1
            else:raise AssertionError('History update crossed deadline')
            assert same_state(before,state(scorer))
        invalid=values[:1].copy();invalid[0,np.flatnonzero(scorer.features[5].ravel())[0]]=6
        for tokens,bad_fact in ((invalid,fact),(values,PrivateInventory(fact.side,fact.ply+1,fact.enemy_total,fact.captures))):
            try:scorer.score(tokens,bad_fact)
            except ValueError:pass
            else:raise AssertionError('Invalid candidate/endpoint accepted')
            assert same_state(before,state(scorer))
    assert max(maximum['hidden'],maximum['spatial'])<=plan['activationTolerance']
    assert max(maximum['single'],maximum['batch'])<=plan['scoreTolerance']
    p95=float(np.quantile(timings,.95));assert p95<=plan['latencyP95Seconds']
    return dict(name=spec['name'],passed=True,observations=observations,decisions=decisions,
        contexts=len(contexts),candidateBatch=plan['candidateBatch'],maximumErrors=maximum,
        masksExactlyEqual=True,maskValuesCompared=mask_values,interruptionsAtomic=True,
        interruptionCases=interruptions,permutationAndDuplicateParity=True,
        endpointAndInvalidCandidateRejected=True,torchFreeImport=True,
        encodedEndpointP95Seconds=p95,weightBytes=archive.stat().st_size,
        weightsSha256=sha(archive),omittedDisabledParameters=sorted(removed))


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);a=p.parse_args();plan=json.loads(a.plan.read_text())
    out=ROOT/plan['output'];out.mkdir(exist_ok=False);started=time.monotonic()
    def timeout(*_):raise TimeoutError('Raw scorer qualification wall limit')
    signal.signal(signal.SIGALRM,timeout);signal.alarm(plan['wallSeconds'])
    try:
        with compute_slot(plan['id']):
            for name,digest in plan['hashes'].items():assert sha(ROOT/name)==digest,name
            setup();torch.manual_seed(plan['seed']);save(out/'protocol.json',plan)
            models=[qualify(m,plan,out) for m in plan['models']]
            for name,digest in plan['hashes'].items():assert sha(ROOT/name)==digest,name
            result=dict(passed=True,models=models,checkedAt=datetime.now(timezone.utc).isoformat(),
                seconds=time.monotonic()-started,sourcePins=len(plan['hashes']),
                trainingFixtureOnly=True,newModelFit=False,predictionGateChanged=False,
                candidateSelected=False,botIntegrated=False,strengthEvidence=False)
            save(out/'review.json',result);print(json.dumps(result,indent=2))
    except BaseException as exc:
        save(out/'failure.json',dict(error=repr(exc),traceback=traceback.format_exc()));raise
    finally:signal.alarm(0)


if __name__=='__main__':
    warnings.simplefilter('error',RuntimeWarning)
    main()

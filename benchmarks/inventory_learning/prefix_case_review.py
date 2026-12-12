"""Replay fixed sampled prefixes to distinguish hard exclusions from low logits.

Explanatory development cases only. No token is newly sampled, no parameter is
changed, and hidden labels enter only after conditional probabilities are saved.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import signal
import sys
import time
import traceback

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
import numpy as np
import torch
from benchmarks.compute_slot import compute_slot
from benchmarks.inventory_learning.archive_review import read,sha
from benchmarks.inventory_learning.data import facts_from_private
from benchmarks.inventory_learning.error_decomposition import save,square_name,TYPES
from research.belief_runtime import InventoryMasks,PrivateInventory
from research.selfplay.inventory_decoder import InventoryConstraints
from research.selfplay.joint_belief import Constraints
from research.selfplay.budget_belief import BudgetInputs
from research.selfplay.spatial_belief import SpatialBelief


def parent_masks(c,tokens):
    used=np.zeros(len(tokens),int);king=used.copy();result=[]
    classes=np.arange(7)
    for i in range(64):
        if c.hidden[i]:
            remaining=c.remaining-used[:,None]-(classes>0)
            kings=c.kings-king[:,None]-(classes==6)
            allowed=((remaining>=0)&(kings>=0)&(remaining>=kings)&(remaining<=c.slots[i])
                &(remaining>=c.required[i])&np.where(classes==0,c.empty[i],c.enemy[i]))
            if i//8 in (0,7):allowed[:,1]=False
            used+=(tokens[:,i]>0);king+=(tokens[:,i]==6)
        else:allowed=np.broadcast_to(classes==c.known[i],(len(tokens),7)).copy()
        assert allowed[np.arange(len(tokens)),tokens[:,i]].all()
        result.append(allowed)
    return np.stack(result,1)


@torch.no_grad()
def replay(model,private,side,ply,tokens,arm):
    f=torch.tensor(private['features'][:ply+1],dtype=torch.float32)[:,None]
    fact=facts_from_private(private,side,[ply])[0]
    h,z=model.sequence(f);hh,zz=h[-1].expand(len(tokens),-1),z[-1].expand(len(tokens),-1,-1)
    x=torch.tensor(tokens,dtype=torch.long)
    inventory=InventoryConstraints(f[-1].expand(len(tokens),-1,-1,-1),[fact]*len(tokens))
    c=inventory if arm=='budget' else inventory.parent
    masks=c.masks(x)
    logits=model.teacher_logits(hh,zz,x,constraints=inventory,use_budget=arm=='budget')
    # Sequential teacher-forced path follows the sampling loop without drawing.
    context=model._contexts(hh,zz);state=hh[None];previous=torch.full((len(x),),7,dtype=torch.long)
    counts=torch.zeros_like(inventory.base);budget=BudgetInputs(inventory);steps=[]
    for i in range(64):
        inputs=torch.cat((context[:,i],model.token(previous)),-1)
        if arm=='budget':inputs=inputs+model.budget_projection(budget.before(i,counts))
        encoded,state=model.decoder(inputs[:,None],state)
        steps.append(model.output(encoded[:,0]));previous=x[:,i]
        counts=inventory.advance(counts,i,x[:,i])
    sequential=torch.stack(steps,1)
    error=float((logits-sequential).abs().max())
    assert error<=3e-5
    probs=logits.masked_fill(~masks,-torch.inf).softmax(-1).numpy()
    unmasked=logits.softmax(-1).numpy()
    independent=InventoryMasks(private['features'][ply],PrivateInventory(fact.side,fact.ply,fact.enemy_total,fact.captures))
    parent=parent_masks(independent,tokens)
    exact=independent.masks(tokens) if arm=='budget' else parent
    assert np.array_equal(exact,masks.numpy())
    assert not (exact & ~parent).any()
    return dict(probabilities=probs,unmasked=unmasked,masks=exact,parentMasks=parent,tokens=tokens),error


def run(plan,out):
    torch.set_num_threads(1);torch.set_num_interop_threads(1)
    torch.use_deterministic_algorithms(True)
    closed=read(ROOT/plan['closedReview'])
    assert closed['integrityPassed'] and closed['developmentGatePassed'] is False
    assert read(ROOT/plan['caseReview'])['passed']
    cases=read(ROOT/plan['cases']);assert len(cases)==6
    games={g['id']:g for g in read(ROOT/plan['dataIndex'])['games'] if g['split']=='development'}
    sealed=read(ROOT/plan['sealedModels']);models={};arrays={};records=[];maxerror=0.
    for case_index,case in enumerate(cases):
        spec=next(s for s in games[case['id']]['streams'] if s['side']==case['side'])
        with np.load(ROOT/spec['path'],allow_pickle=False) as raw:
            private={k:raw[k].copy() for k in ('features','decisions','enemy_totals','captured_counts')}
        for arm in ('raw','budget'):
            name=case[arm];entry=sealed[name]
            if name not in models:
                assert sha(ROOT/entry['checkpoint'])==entry['sha256']
                checkpoint=torch.load(ROOT/entry['checkpoint'],map_location='cpu',weights_only=True)
                model=SpatialBelief(attention_enabled=False).eval();model.load_state_dict(checkpoint['state'])
                assert checkpoint['modes']==dict(attention_enabled=False,use_budget=arm=='budget')
                models[name]=model
            folder=ROOT/plan['studyOutput']/('evaluate-'+name)
            with np.load(folder/'draws.npz',allow_pickle=False) as draws:tokens=draws[case['rawKey']]
            values,error=replay(models[name],private,case['side'],case['ply'],tokens,arm)
            key=f'case-{case_index}-{arm}';maxerror=max(maxerror,error)
            with (out/(key+'.npz')).open('xb') as handle:np.savez_compressed(handle,**values)
            arrays[(case_index,arm)]=values
            records.append(dict(key=key,checkpoint=entry,case=case_index,arm=arm,logitPathMaxError=error))
    # Annotated explanatory cases are already known; scoring arrays are opened
    # only after predictions are saved. No annotation enters model inputs.
    save(out/'prediction-manifest.json',dict(records=records,scoringTargetArraysOpened=False,
        hashes={p.name:sha(p) for p in out.glob('case-*.npz')}))
    details=[]
    for ci,case in enumerate(cases):
        spec=next(s for s in games[case['id']]['streams'] if s['side']==case['side'])
        with np.load(ROOT/spec['path'],allow_pickle=False) as raw:
            y=raw['targets'][case['index']];hidden=~raw['features'][case['ply'],12].reshape(64)
        model_rows={}
        for arm in ('raw','budget'):
            a=arrays[(ci,arm)];squares=[]
            for i in np.flatnonzero(hidden):
                chosen=int(y[i]);allowed=a['masks'][:,i,chosen];parent=a['parentMasks'][:,i,chosen]
                assert not (allowed & ~parent).any()
                probability=a['probabilities'][:,i,chosen]
                squares.append(dict(square=square_name(int(i),case['side']),canonicalIndex=int(i),trueType=TYPES[chosen],
                    excludedFraction=float((~allowed).mean()),parentExcludedFraction=float((~parent).mean()),
                    inventoryOnlyExcludedFraction=float((parent & ~allowed).mean()),
                    sampledTrueFrequency=float((a['tokens'][:,i]==chosen).mean()),
                    conditionalTrueProbability=float(probability.mean()),
                    meanTrueProbabilityWhenAllowed=float(probability[allowed].mean()) if allowed.any() else None,
                    unmaskedTrueProbability=float(a['unmasked'][:,i,chosen].mean())))
            model_rows[arm]=squares
        details.append(dict(case=case,models=model_rows))
    save(out/'case-analysis.json',details)
    return dict(passed=True,cases=len(cases),prefixBatches=len(records),sampledPrefixes=len(records)*64,
        squareMaskAudits=len(records)*64*64,independentMaskParity=True,sequentialLogitMaxError=maxerror,
        allProbabilitiesSavedBeforeScoringTargets=True,annotatedCasesKnownInAdvance=True,
        newSamples=0,newFit=False,modelSelection=False,
        postHocDevelopmentOnly=True,originalGatesUnchanged=True,strengthEvidence=False)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);a=p.parse_args()
    plan=read(a.plan);out=ROOT/plan['output'];out.mkdir(exist_ok=False);start=time.monotonic()
    def timeout(*_):raise TimeoutError('Fixed prefix case replay wall limit')
    signal.signal(signal.SIGALRM,timeout);signal.alarm(plan['wallSeconds'])
    try:
        with compute_slot(plan['id']):
            for path,digest in plan['hashes'].items():assert sha(ROOT/path)==digest,path
            save(out/'protocol.json',plan);result=run(plan,out)
            for path,digest in plan['hashes'].items():assert sha(ROOT/path)==digest,path
            result.update(checkedAt=datetime.now(timezone.utc).isoformat(),seconds=time.monotonic()-start,sourcePins=len(plan['hashes']))
            save(out/'review.json',result);print(json.dumps(result,indent=2))
    except BaseException as error:
        save(out/'failure.json',dict(error=repr(error),traceback=traceback.format_exc()));raise
    finally:signal.alarm(0)

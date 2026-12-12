"""Training-only audit of inventory pressure during unchanged model sampling.

Hooks record logits/masks without changing outputs or random draws. Referee
labels enter the audit only after both instrumented and canonical sampling.
No model fitting, alternate decoder, bot or held-out evaluation is performed.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import signal
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
import numpy as np
import torch
from benchmarks.compute_slot import compute_slot
from benchmarks.inventory_learning.data import facts_from_private
from benchmarks.joint_belief.evaluate import check_observation,context_indices
from benchmarks.joint_belief.fit import setup
from benchmarks.joint_belief.inventory_review import possible
from research.selfplay.inventory_decoder import InventoryConstraints,sample
from research.selfplay.joint_belief import Constraints,JointBelief


def read(path):return json.loads(Path(path).read_text())
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def save(path,value):
    with Path(path).open('x') as handle:json.dump(value,handle,indent=2,allow_nan=False)


@torch.no_grad()
def generate(model,features,fact,decoder,seed,count,record):
    # This boundary accepts only the authenticated private prefix and inventory.
    tensor=torch.tensor(features,dtype=torch.float32)[:,None]
    h,z=model.sequence(tensor)
    current=tensor[-1].expand(count,-1,-1,-1)
    h,z=h[-1].expand(count,-1),z[-1].expand(count,-1,-1)
    constraint=(InventoryConstraints(current,[fact]*count) if decoder=='inventory'
                else Constraints.from_private(current,[fact.enemy_total]*count))
    allowed,parents,logits=[],[],[]
    original=constraint.allowed
    def capture(index,*args):
        mask=original(index,*args)
        if len(allowed)<64:
            assert index==len(allowed)
            parent=(constraint.parent.allowed(index,args[0].sum(-1),args[0][:,6])
                    if decoder=='inventory' else mask)
            assert not (mask & ~parent).any()
            allowed.append(mask.cpu().numpy().copy());parents.append(parent.cpu().numpy().copy())
        return mask
    hook=None
    if record:
        constraint.allowed=capture
        hook=model.output.register_forward_hook(lambda _module,_args,out:logits.append(out.detach().cpu().numpy().copy()))
    try:
        generator=torch.Generator().manual_seed(seed)
        if decoder=='inventory':tokens,ll=sample(model,h,z,constraint,generator=generator)
        else:tokens,ll=model.sample(h,z,constraint,generator=generator)
    finally:
        if hook is not None:hook.remove()
        constraint.allowed=original
    if not record:return tokens.numpy(),ll.numpy(),None
    assert len(allowed)==len(parents)==len(logits)==64
    return tokens.numpy(),ll.numpy(),dict(allowed=np.stack(allowed,1),parent=np.stack(parents,1),logits=np.stack(logits,1))


def summarize(rows):
    def mean(values):return float(np.mean(values)) if values else None
    result={}
    for field in ('sampleBrier','integratedBrier','forcedRate','inventoryOnlyForcedRate'):
        result[field]={part:mean([r[field][part] for r in rows if r[field][part] is not None])
                       for part in ('all','early','late')}
    result['contexts']=len(rows)
    return result


def run(plan,output):
    setup()
    index=read(ROOT/plan['index'])
    indexed={r['id']:r for r in index['games']}
    arrays={};rows=[];count=0;trace_bytes=0
    for config in plan['models']:
        checkpoint=ROOT/config['checkpoint']
        model=JointBelief().eval()
        model.load_state_dict(torch.load(checkpoint,map_location='cpu',weights_only=True)['state'])
        name=config['name']
        for game in plan['games']:
            source=indexed[game['id']]
            assert source['split']=='train' and source['group']==game['group']
            for item in source['streams']:
                with np.load(ROOT/item['path'],allow_pickle=False) as raw:
                    stream={k:raw[k] for k in raw.files}
                stream['side']=item['side']
                indices=context_indices(stream)
                for position in indices:
                    ply=int(stream['decisions'][position])
                    fact=facts_from_private(stream,stream['side'],[ply])[0]
                    seed=int.from_bytes(hashlib.sha256(
                        f"{plan['samplingSeed']}|{game['id']}|{stream['side']}|{ply}".encode()).digest()[:8],'little')%(2**63-1)
                    prefix=stream['features'][:ply+1]
                    tokens,ll,traces=generate(model,prefix,fact,config['decoder'],seed,plan['samples'],True)
                    reference,refll,_=generate(model,prefix,fact,config['decoder'],seed,plan['samples'],False)
                    assert np.array_equal(tokens,reference) and np.array_equal(ll,refll)
                    check_observation(tokens,stream,ply)
                    validity=np.array([possible(x,fact.captures,stream['side'],ply) for x in tokens])
                    if config['decoder']=='inventory':assert validity.all()
                    logits=torch.tensor(traces['logits'])
                    mask=torch.tensor(traces['allowed'])
                    probabilities=logits.masked_fill(~mask,-torch.inf).softmax(-1).numpy()
                    assert np.isfinite(probabilities).all()
                    assert np.allclose(probabilities.sum(-1),1.,atol=2e-6,rtol=0)
                    # Hidden labels are opened only after proposal/parity/view checks.
                    target=stream['targets'][position]
                    hidden=~prefix[-1,12].reshape(64)
                    eligible=np.flatnonzero(hidden)
                    assert len(eligible)>0
                    half=len(eligible)//2
                    parts=dict(all=eligible,early=eligible[:half],late=eligible[half:])
                    histogram=(tokens[:,:,None]==np.arange(7)[None,None]).mean(0)
                    integrated=probabilities.mean(0)
                    actual=np.eye(7)[target]
                    metrics=dict(sampleBrier=((histogram-actual)**2).sum(-1),
                                 integratedBrier=((integrated-actual)**2).sum(-1),
                                 forcedRate=(traces['allowed'].sum(-1)==1).mean(0),
                                 inventoryOnlyForcedRate=((traces['allowed'].sum(-1)==1)&(traces['parent'].sum(-1)>1)).mean(0))
                    key=str(count);count+=1
                    arrays[key+'-tokens']=tokens.astype(np.int8)
                    arrays[key+'-allowed']=traces['allowed'];arrays[key+'-parent']=traces['parent']
                    arrays[key+'-probabilities']=probabilities
                    trace_bytes+=sum(arrays[key+suffix].nbytes for suffix in ('-tokens','-allowed','-parent','-probabilities'))
                    assert trace_bytes<=plan['resources']['maximumTraceBytes']
                    rows.append(dict(model=name,game=game['id'],group=game['group'],side=stream['side'],ply=ply,
                        index=position,seed=seed,rawKey=key,invalidInventories=int((~validity).sum()),
                        **{field:{part:float(values[cells].mean()) if len(cells) else None for part,cells in parts.items()}
                           for field,values in metrics.items()}))
        save(output/(name+'-rows.json'),[r for r in rows if r['model']==name])
    summaries={c['name']:summarize([r for r in rows if r['model']==c['name']]) for c in plan['models']}
    comparisons={}
    for seed in plan['fitSeeds']:
        candidate=summaries[f'inventory_train-{seed}-inventory']
        raw=summaries[f'raw_train-{seed}-raw']
        early=candidate['integratedBrier']['early']-raw['integratedBrier']['early']
        late=candidate['integratedBrier']['late']-raw['integratedBrier']['late']
        pressure=candidate['inventoryOnlyForcedRate']['late']-candidate['inventoryOnlyForcedRate']['early']
        comparisons[str(seed)]=dict(earlyIntegratedBrierExcess=early,lateIntegratedBrierExcess=late,
            lateMinusEarlyInventoryOnlyForcedRate=pressure,
            supportsLatePressurePattern=late>early and pressure>0,
            causalClaim=False)
    with (output/'traces.npz').open('xb') as handle:np.savez_compressed(handle,**arrays)
    return dict(integrityPassed=True,models=summaries,comparisons=comparisons,
        patternInBothSeeds=all(x['supportsLatePressurePattern'] for x in comparisons.values()),
        contexts=count,rawDraws=count*plan['samples'],canonicalParityDraws=count*plan['samples'],
        originalSamplingUnchanged=True,trainingOnly=True,modelTrained=False,
        heldoutDataUsed=False,causalClaim=False,strengthEvidence=False,automaticGames=False,
        traceBytes=trace_bytes,tracesSha256=sha(output/'traces.npz'))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);args=p.parse_args()
    plan=read(args.plan);out=ROOT/plan['output'];out.mkdir(exist_ok=False);started=time.monotonic()
    def timeout(*_):raise TimeoutError('Sequence diagnostic wall budget')
    signal.signal(signal.SIGALRM,timeout)
    try:
        with compute_slot(plan['id']):
            signal.alarm(plan['resources']['wallSeconds'])
            for path,digest in plan['hashes'].items():assert sha(ROOT/path)==digest,path
            save(out/'protocol.json',plan)
            result=run(plan,out)
            for path,digest in plan['hashes'].items():assert sha(ROOT/path)==digest,path
            result.update(checkedAt=datetime.now(timezone.utc).isoformat(),seconds=time.monotonic()-started)
            save(out/'review.json',result)
            print(json.dumps({k:v for k,v in result.items() if k!='models'},indent=2))
    except BaseException as error:
        save(out/'failure.json',dict(error=repr(error),seconds=time.monotonic()-started));raise

"""Reconstruct every saved diagnostic marginal and private constraint mask."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
import numpy as np
import torch
from benchmarks.compute_slot import compute_slot
from benchmarks.inventory_learning.data import facts_from_private
from benchmarks.joint_belief.fit import setup
from benchmarks.joint_belief.evaluate import check_observation
from benchmarks.joint_belief.inventory_review import possible
from research.selfplay.inventory_decoder import InventoryConstraints
from research.selfplay.joint_belief import Constraints
from benchmarks.inventory_learning.sequence_diagnostic import read,save,sha


def review(plan):
    parent=read(ROOT/plan['studyProtocol']);folder=ROOT/parent['output'];expected=read(folder/'review.json')
    index={g['id']:g for g in read(ROOT/parent['index'])['games']}
    streams={}
    for game in parent['games']:
        row=index[game['id']];assert row['split']=='train'
        for item in row['streams']:
            with np.load(ROOT/item['path'],allow_pickle=False) as raw:stream={k:raw[k] for k in raw.files}
            stream['side']=item['side'];streams[(game['id'],item['side'])]=stream
    assert sha(folder/'traces.npz')==expected['tracesSha256']
    checked=draws=0;seen=set();summaries={}
    with np.load(folder/'traces.npz',allow_pickle=False) as archive:
        for config in parent['models']:
            records=read(folder/(config['name']+'-rows.json'));assert len(records)==128
            metrics={f:{p:[] for p in ('all','early','late')} for f in ('sampleBrier','integratedBrier','forcedRate','inventoryOnlyForcedRate')}
            for r in records:
                stream=streams[(r['game'],r['side'])];ply=r['ply'];position=r['index']
                assert int(stream['decisions'][position])==ply
                raw={suffix:archive[r['rawKey']+'-'+suffix] for suffix in ('tokens','allowed','parent','probabilities')}
                assert r['rawKey'] not in seen;seen.add(r['rawKey'])
                tokens=raw['tokens'];assert tokens.shape==(64,64) and tokens.dtype==np.int8
                private=torch.tensor(stream['features'][ply],dtype=torch.float32)[None].expand(64,-1,-1,-1)
                fact=facts_from_private(stream,r['side'],[ply])[0]
                controls=Constraints.from_private(private,[fact.enemy_total]*64)
                target=torch.tensor(tokens,dtype=torch.long)
                reference_parent=controls.masks(target).numpy()
                reference=(InventoryConstraints(private,[fact]*64).masks(target).numpy()
                           if config['decoder']=='inventory' else reference_parent)
                assert np.array_equal(raw['allowed'],reference) and np.array_equal(raw['parent'],reference_parent)
                q=raw['probabilities'];assert q.shape==(64,64,7)
                assert np.isfinite(q).all() and (q>=0).all() and np.all(q[~reference]==0)
                assert np.allclose(q.sum(-1),1.,rtol=0,atol=2e-6)
                check_observation(tokens,stream,ply)
                valid=[possible(row,fact.captures,r['side'],ply) for row in tokens]
                assert sum(not x for x in valid)==r['invalidInventories']
                if config['decoder']=='inventory':assert all(valid)
                actual=stream['targets'][position]
                empirical=np.stack([np.bincount(tokens[:,j],minlength=7)/64 for j in range(64)])
                # Match saved float32 reduction, then use an independent Brier identity.
                integrated=q.mean(0).astype(np.float64)
                values={}
                for field,probs in [('sampleBrier',empirical),('integratedBrier',integrated)]:
                    values[field]=(probs**2).sum(-1)-2*probs[np.arange(64),actual]+1
                values['forcedRate']=(reference.sum(-1)==1).mean(0)
                values['inventoryOnlyForcedRate']=((reference.sum(-1)==1)&(reference_parent.sum(-1)>1)).mean(0)
                squares=np.flatnonzero(~stream['features'][ply,12].reshape(64));middle=len(squares)//2
                for part,cells in dict(all=squares,early=squares[:middle],late=squares[middle:]).items():
                    for field,errors in values.items():
                        v=float(errors[cells].mean()) if len(cells) else None
                        assert (v is None and r[field][part] is None) or abs(v-r[field][part])<1e-12
                        if v is not None:metrics[field][part].append(v)
                checked+=1;draws+=len(tokens)
            summary={f:{p:float(np.mean(v)) if v else None for p,v in pieces.items()} for f,pieces in metrics.items()}
            for field,parts in summary.items():
                for part,value in parts.items():assert abs(value-expected['models'][config['name']][field][part])<1e-12
            summaries[config['name']]=summary
        assert set(archive.files)=={key+'-'+suffix for key in seen for suffix in ('tokens','allowed','parent','probabilities')}
    comparisons={}
    for seed in parent['fitSeeds']:
        c=summaries[f'inventory_train-{seed}-inventory'];b=summaries[f'raw_train-{seed}-raw']
        early=c['integratedBrier']['early']-b['integratedBrier']['early']
        late=c['integratedBrier']['late']-b['integratedBrier']['late']
        pressure=c['inventoryOnlyForcedRate']['late']-c['inventoryOnlyForcedRate']['early']
        comparisons[str(seed)]=dict(earlyIntegratedBrierExcess=early,lateIntegratedBrierExcess=late,
            lateMinusEarlyInventoryOnlyForcedRate=pressure,supportsLatePressurePattern=late>early and pressure>0,causalClaim=False)
        reference=expected['comparisons'][str(seed)]
        for key,value in comparisons[str(seed)].items():assert abs(value-reference[key])<1e-12
    assert checked==expected['contexts'] and draws==expected['rawDraws']
    return dict(passed=True,contexts=checked,draws=draws,comparisons=comparisons,
        allSavedArraysAccounted=True,allPrivateMasksReconstructed=True,allOfficialViewsPassed=True,
        independentInventoryChecksPassed=True,independentBrierArithmeticPassed=True,
        trainingOnly=True,causalClaim=False,strengthEvidence=False)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--plan',type=Path,required=True);args=parser.parse_args()
    plan=read(args.plan);out=ROOT/plan['output'];out.mkdir(exist_ok=False);began=time.monotonic()
    with compute_slot(plan['id']):
        setup();save(out/'protocol.json',plan)
        try:
            for name,digest in plan['hashes'].items():assert sha(ROOT/name)==digest,name
            result=review(plan)
            for name,digest in plan['hashes'].items():assert sha(ROOT/name)==digest,name
            result.update(checkedAt=datetime.now(timezone.utc).isoformat(),seconds=time.monotonic()-began)
            save(out/'review.json',result);print(json.dumps(result,indent=2))
        except BaseException as error:
            save(out/'failure.json',dict(error=repr(error),seconds=time.monotonic()-began));raise

"""Development evaluation only, after every fixed-epoch fit has been sealed."""
import argparse
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
import numpy as np
import torch
from benchmarks.inventory_learning.spatial_data import ARMS,load_games,metric,predict,read,save,sha
from benchmarks.inventory_learning.data import facts_from_private
from benchmarks.joint_belief.evaluate import check_observation,context_indices
from benchmarks.joint_belief.fit import setup
from benchmarks.joint_belief.inventory_review import possible
from research.selfplay.inventory_decoder import InventoryConstraints
from research.selfplay.inventory_feasibility import analyze_placement
from research.selfplay.joint_belief import Constraints,JointBelief


from benchmarks.inventory_learning.budget_evaluate import sampling as base_sampling, draw as base_draw
from benchmarks.inventory_learning.spatial_data import make_model, modes, mapped_arm


def evaluate(plan,arm,seed,output):
    setup();start=time.monotonic();folder=ROOT/plan['output']
    selected=read(folder/'sealed-models.json')[f'{arm}-{seed}']
    assert sha(ROOT/selected['checkpoint'])==selected['sha256']
    checkpoint=torch.load(ROOT/selected['checkpoint'],map_location='cpu',weights_only=True)
    assert (checkpoint['arm'],checkpoint['seed'],checkpoint['epoch'])==(arm,seed,plan['fit']['epochs'])
    assert checkpoint['modes']==modes(arm)
    model=make_model(arm).eval();model.load_state_dict(checkpoint['state'])
    games,opened=load_games(plan,'development')
    predictions=predict(model,games,arm,batch_games=plan['fit']['batchGames'])
    save(output/'development-likelihoods.json',predictions)
    rows,arrays,contexts=base_sampling(model,games,mapped_arm(arm),plan['evaluation']['samplingSeed'])
    save(output/'development-samples.json',rows)
    with (output/'draws.npz').open('xb') as f:np.savez_compressed(f,**arrays)
    contexts=contexts[:plan['evaluation']['latencyContexts']]
    assert len(contexts)==plan['evaluation']['latencyContexts']
    for _,_,_,stream,index,draw_seed,_ in contexts:base_draw(model,stream,index,mapped_arm(arm),draw_seed)
    times=[]
    for repetition in range(plan['evaluation']['latencyRepeats']):
        for ply,game,side,stream,index,draw_seed,key in contexts:
            before=time.perf_counter();actual,_=base_draw(model,stream,index,mapped_arm(arm),draw_seed)
            elapsed=time.perf_counter()-before
            assert np.array_equal(actual,arrays[key])
            times.append(dict(game=game,side=side,ply=ply,repetition=repetition,seconds=elapsed))
    examples=[e for r in rows for s in r['streams'] for e in s['examples']]
    save(output/'result.json',dict(arm=arm,seed=seed,modes=modes(arm),selected=selected,games=len(games),postNll=metric(predictions),
        sampledContexts=len(examples),invalidInventories=sum(e['invalidInventories'] for e in examples),
        drawsSha256=sha(output/'draws.npz'),openedDataFiles=opened,seconds=time.monotonic()-start,
        latency=times,latencyP95Seconds=float(np.percentile([r['seconds'] for r in times],95)),
        latencyIncludes='Full private-prefix encoding,64draws and independent observation/inventory audit',
        developmentOnly=True,strengthEvidence=False))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--arm',choices=ARMS,required=True);p.add_argument('--seed',type=int,required=True)
    p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    evaluate(read(a.plan),a.arm,a.seed,a.output)

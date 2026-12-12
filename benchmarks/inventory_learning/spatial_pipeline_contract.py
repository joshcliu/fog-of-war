"""Small end-to-end development pipeline on already-used training fixtures."""
import argparse
from copy import deepcopy
from pathlib import Path
import resource
import signal
import subprocess
import sys
import time
import traceback

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
import numpy as np
import torch
from benchmarks.compute_slot import compute_slot
from benchmarks.inventory_learning.spatial_data import ARMS,batch,game_loss,load_games,read,save,sha
from benchmarks.inventory_learning.data import facts_from_private
from benchmarks.joint_belief.fit import setup
from benchmarks.inventory_learning.spatial_data import make_model, check_gradients, modes
from research.selfplay.inventory_decoder import InventoryConstraints
from research.selfplay.joint_belief import Constraints


def mechanics(plan):
    setup();torch.manual_seed(plan['contractSeed']);base=make_model('raw')
    games,_=load_games(plan,'fit');records={}
    for arm in ARMS:
        cached,reference=make_model(arm),make_model(arm)
        cached.load_state_dict(base.state_dict());reference.load_state_dict(base.state_dict())
        values,valid,counts=batch(cached,games,'cpu',arm)
        actual=game_loss(values,valid,counts);actual.backward()
        losses=[]
        for game in games:
            sides=[]
            for stream in game['streams']:
                f=torch.tensor(stream['features'],dtype=torch.float32)[:,None]
                h,z=reference.sequence(f);times=torch.tensor(stream['decisions']);target=torch.tensor(stream['targets'])
                if arm=='raw':c=Constraints.from_private(f[times,0],stream['enemy_totals'][times])
                else:c=InventoryConstraints(f[times,0],facts_from_private(stream,stream['side']))
                ll=reference.log_prob(h[times,0],z[times,0],target,c,use_budget=arm!='raw')
                hidden=(f[times,0,12]==0).sum((1,2));keep=hidden>0
                if keep.any():sides.append((-ll/hidden.clamp_min(1))[keep].mean())
            losses.append(torch.stack(sides).mean())
        expected=torch.stack(losses).mean();expected.backward()
        torch.testing.assert_close(actual,expected,atol=2e-5,rtol=2e-5)
        maximum=0.
        for (name,a),(name2,b) in zip(cached.named_parameters(),reference.named_parameters()):
            assert name==name2
            if a.grad is None or b.grad is None:
                assert a.grad is None and b.grad is None
                assert name.startswith('context_') and arm!='spatial' or name=='budget_projection.weight' and arm=='raw'
            else:
                assert torch.isfinite(a.grad).all() and torch.isfinite(b.grad).all()
                torch.testing.assert_close(a.grad,b.grad,atol=2e-5,rtol=2e-5)
                maximum=max(maximum,float((a.grad-b.grad).abs().max()))
        check_gradients(cached,arm);check_gradients(reference,arm)
        records[arm]=dict(lossDifference=abs(float(actual.detach()-expected.detach())),maximumGradientDifference=maximum)
    return dict(passed=True,arms=records,cacheAndUncachedGradientParity=True)


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);a=p.parse_args();plan=read(a.plan)
    output=ROOT/plan['output'];output.mkdir(exist_ok=False);start=time.monotonic()
    def timeout(*_):raise TimeoutError('Spatial pipeline contract wall limit')
    signal.signal(signal.SIGALRM,timeout);signal.alarm(plan['wallSeconds'])
    try:
        with compute_slot(plan['id']) as fd:
            for name,digest in plan['hashes'].items():assert sha(ROOT/name)==digest,name
            save(output/'protocol.json',plan)
            save(output/'mechanics.json',mechanics(plan))
            executions=[]
            def run(script,folder,*args):
                folder.mkdir(exist_ok=False)
                cmd=[sys.executable,'-B',str(ROOT/script),'--plan',str(a.plan.resolve()),'--output',str(folder),*args]
                with (folder/'stdout.txt').open('x') as out,(folder/'stderr.txt').open('x') as err:
                    r=subprocess.run(cmd,cwd=ROOT,stdout=out,stderr=err,pass_fds=(fd,),timeout=120)
                record=dict(command=cmd,returncode=r.returncode)
                save(folder/'execution.json',record);executions.append(record)
                assert r.returncode==0,folder
            jobs=[(arm,seed) for seed in plan['fit']['seeds'] for arm in ARMS]
            for arm,seed in jobs:
                run('benchmarks/inventory_learning/spatial_fit.py',output/f'{arm}-{seed}','--arm',arm,'--seed',str(seed))
            sealed={f'{arm}-{seed}':read(output/f'{arm}-{seed}/result.json')['selected'] for arm,seed in jobs}
            save(output/'sealed-models.json',sealed)
            for arm,seed in jobs:
                run('benchmarks/inventory_learning/spatial_evaluate.py',output/f'evaluate-{arm}-{seed}','--arm',arm,'--seed',str(seed))
            run('benchmarks/inventory_learning/spatial_review.py',output/'review')
            review=read(output/'review/result.json');assert review['integrityPassed']
            for name,digest in plan['hashes'].items():assert sha(ROOT/name)==digest,name
            save(output/'result.json',dict(passed=True,executions=executions,reviewPassed=True,
                originalTrainingFixturesOnly=True,predictionClaim=False,strengthClaim=False,
                toyDevelopmentGateIgnored=True,seconds=time.monotonic()-start,
                maxChildRssRaw=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss))
            print('Spatial cache, gradients and three-arm pipeline passed.',flush=True)
    except BaseException as error:
        save(output/'failure.json',dict(error=repr(error),traceback=traceback.format_exc()));raise
    finally:signal.alarm(0)


if __name__=='__main__':main()

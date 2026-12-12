"""Matched decoder/cache/gradient and fit-score-audit contract on old fixtures."""
import argparse
from copy import deepcopy
from pathlib import Path
import signal,subprocess,sys,time,traceback
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
import numpy as np
import torch
from benchmarks.compute_slot import compute_slot
from benchmarks.inventory_learning.ordered_data import ARMS,batch,game_loss,load_games,read,save,sha,direction
from benchmarks.inventory_learning.data import facts_from_private
from benchmarks.joint_belief.fit import setup
from research.selfplay.ordered_belief import OrderedBudgetBelief,FORWARD,REVERSE
from research.selfplay.ordered_inventory import OrderedInventory
from research.selfplay.joint_belief import JointBelief,Constraints


def reference_loss(model,games,arm,epoch):
    losses=[]
    for game in games:
        sides=[]
        for s in game['streams']:
            f=torch.tensor(s['features'],dtype=torch.float32)[:,None];h,z=model.sequence(f);steps=s['decisions'];target=torch.tensor(s['targets'],dtype=torch.long)
            f,h,z=f[steps,0],h[steps,0],z[steps,0];facts=facts_from_private(s,s['side'])
            if arm=='raw':
                masks=Constraints.from_private(f,s['enemy_totals'][steps]).masks(target)
                raw=JointBelief.teacher_logits(model,h,z,target)
                ll=raw.masked_fill(~masks,-torch.inf).log_softmax(-1).gather(2,target[:,:,None]).squeeze(-1).sum(-1)
            elif arm=='mixture' and epoch is None:ll=model.mixture_log_prob(h,z,target,f,facts)
            else:
                order=REVERSE if arm=='mixture' and direction(game['id'],epoch) else FORWARD
                ll=model.log_prob(h,z,target,OrderedInventory(f,facts,order))
            hidden=(f[:,12]==0).sum((1,2));keep=hidden>0
            if keep.any():sides.append((-ll/hidden.clamp_min(1))[keep].mean())
        losses.append(torch.stack(sides).mean())
    return torch.stack(losses).mean()


def mechanics(plan):
    setup();torch.manual_seed(plan['contractSeed']);base=OrderedBudgetBelief();games,_=load_games(plan,'fit');records={}
    for arm,epoch in [('raw',1),('forward',1),('mixture',1),('mixture',2),('mixture',None)]:
        cached,ref=deepcopy(base),deepcopy(base)
        loss=game_loss(*batch(cached,games,'cpu',arm,epoch));expected=reference_loss(ref,games,arm,epoch)
        loss.backward();expected.backward();torch.testing.assert_close(loss,expected,atol=2e-5,rtol=2e-5)
        maximum=0.
        for (name,a),(name2,b) in zip(cached.named_parameters(),ref.named_parameters()):
            assert name==name2
            if a.grad is None or b.grad is None:assert a.grad is None and b.grad is None and name=='budget_projection.weight' and arm=='raw'
            else:
                torch.testing.assert_close(a.grad,b.grad,atol=2e-5,rtol=2e-5)
                maximum=max(maximum,float((a.grad-b.grad).abs().max()))
        records[f'{arm}-{epoch}']=dict(lossDifference=abs(float(loss.detach()-expected.detach())),maxGradientDifference=maximum)
    for game in games:assert sum(direction(game['id'],e) for e in range(1,25))==12
    return dict(passed=True,records=records,matchedTargetCount=True,balancedOrderSchedule=True)


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);a=p.parse_args();plan=read(a.plan)
    out=ROOT/plan['output'];out.mkdir(exist_ok=False);start=time.monotonic()
    def timeout(*_):raise TimeoutError('Ordered pipeline qualification wall limit')
    signal.signal(signal.SIGALRM,timeout);signal.alarm(plan['wallSeconds'])
    try:
        with compute_slot(plan['id']) as fd:
            for path,digest in plan['hashes'].items():assert sha(ROOT/path)==digest,path
            save(out/'protocol.json',plan);save(out/'mechanics.json',mechanics(plan));executions=[]
            def run(script,folder,*args):
                folder.mkdir(exist_ok=False)
                command=[sys.executable,'-B',script,'--plan',str(a.plan.resolve()),'--output',str(folder),*args]
                with (folder/'stdout.txt').open('x') as stdout,(folder/'stderr.txt').open('x') as stderr:
                    result=subprocess.run(command,cwd=ROOT,stdout=stdout,stderr=stderr,pass_fds=(fd,),timeout=180)
                record=dict(command=command,returncode=result.returncode);save(folder/'execution.json',record);executions.append(record);assert result.returncode==0,folder
            jobs=[(arm,seed) for seed in plan['fit']['seeds'] for arm in ARMS]
            for arm,seed in jobs:run('benchmarks/inventory_learning/ordered_fit.py',out/f'{arm}-{seed}','--arm',arm,'--seed',str(seed))
            save(out/'sealed-models.json',{f'{a}-{s}':read(out/f'{a}-{s}/result.json')['selected'] for a,s in jobs})
            for arm,seed in jobs:run('benchmarks/inventory_learning/ordered_evaluate.py',out/f'evaluate-{arm}-{seed}','--arm',arm,'--seed',str(seed))
            run('benchmarks/inventory_learning/ordered_review.py',out/'review');assert read(out/'review/result.json')['integrityPassed']
            for path,digest in plan['hashes'].items():assert sha(ROOT/path)==digest,path
            save(out/'result.json',dict(passed=True,executions=executions,seconds=time.monotonic()-start,sourcePins=len(plan['hashes']),originalTrainingFixturesOnly=True,fixturePredictionGateIgnored=True,strengthEvidence=False))
            print('Ordered pipeline qualification passed.',flush=True)
    except BaseException as error:
        save(out/'failure.json',dict(error=repr(error),traceback=traceback.format_exc()));raise
    finally:signal.alarm(0)


if __name__=='__main__':main()

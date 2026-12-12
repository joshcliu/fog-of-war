"""Host cache contracts and optional GPU arithmetic/throughput qualification."""
import argparse
from copy import deepcopy
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
import numpy as np
import torch
from benchmarks.inventory_learning.ordered_pipeline_contract import mechanics
from benchmarks.inventory_learning.ordered_data import ARMS,batch,game_loss,load_games,read,save
from research.selfplay.ordered_belief import OrderedBudgetBelief

def make_model(arm):return OrderedBudgetBelief()

def check_gradients(model,arm):
    for name,p in model.named_parameters():
        if name=="budget_projection.weight" and arm=="raw":assert p.grad is None
        else:assert p.grad is not None and torch.isfinite(p.grad).all()


def gpu_probe(plan, fixture):
    assert torch.cuda.device_count()==1
    torch.cuda.set_per_process_memory_fraction(min(.9,12*1024**3/torch.cuda.get_device_properties(0).total_memory))
    games,_=load_games(fixture,'fit')
    # Duplicate only old training fixtures to represent the registered four-game batch.
    games=(games*4)[:4]
    result={}
    for arm in ARMS:
        torch.manual_seed(plan['probeSeed']);cpu=make_model(arm);gpu=deepcopy(cpu).cuda()
        def step(model,device):
            model.zero_grad(set_to_none=True)
            loss=game_loss(*batch(model,games,device,arm,epoch=1));loss.backward();check_gradients(model,arm)
            assert torch.isfinite(loss) and all(p.grad is None or torch.isfinite(p.grad).all() for p in model.parameters())
            return loss.detach()
        a,b=step(cpu,'cpu'),step(gpu,'cuda').cpu()
        torch.testing.assert_close(a,b,atol=2e-4,rtol=2e-4)
        maximum=0.;saved={}
        for (name,p),(other,q) in zip(cpu.named_parameters(),gpu.named_parameters()):
            assert name==other and (p.grad is None)==(q.grad is None)
            if p.grad is not None:
                target=q.grad.cpu();torch.testing.assert_close(p.grad,target,atol=2e-4,rtol=2e-4)
                maximum=max(maximum,float((p.grad-target).abs().max()));saved[name]=target.clone()
        repeat=step(gpu,'cuda').cpu();assert torch.equal(b,repeat)
        assert all(torch.equal(dict(gpu.named_parameters())[n].grad.cpu(),g) for n,g in saved.items())
        timings={}
        for device,model in (('cpu',cpu),('cuda',gpu)):
            for _ in range(3):step(model,device)
            values=[]
            for _ in range(8):
                if device=='cuda':torch.cuda.synchronize()
                start=time.perf_counter();step(model,device)
                if device=='cuda':torch.cuda.synchronize()
                values.append(time.perf_counter()-start)
            timings[device]=values
        result[arm]=dict(lossDifference=float(abs(a-b)),maximumGradientDifference=maximum,
            exactGpuRepeat=True,seconds=timings,median={k:float(np.median(v)) for k,v in timings.items()})
    return dict(passed=True,arms=result,deviceName=torch.cuda.get_device_name(0),
        peakGpuAllocatedBytes=torch.cuda.max_memory_allocated(),originalTrainingFixturesOnly=True,noOptimizer=True)


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True);p.add_argument('--gpu',action='store_true');a=p.parse_args()
    plan=read(a.plan);fixture=read(ROOT/plan['fixtureProtocol']);fixture=dict(fixture,contractSeed=plan['contractSeed'])
    result=mechanics(fixture)
    if a.gpu:result['gpuProbe']=gpu_probe(plan,fixture)
    save(a.output,dict(result,contractSeed=plan['contractSeed'],device='cuda' if a.gpu else 'cpu',originalTrainingFixturesOnly=True))


if __name__=='__main__':main()

"""Exhaustive synthetic checks for order-aware masks and private budget inputs."""
import argparse
from datetime import datetime,timezone
import itertools
from pathlib import Path
import signal
import sys
import time
import traceback

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
import torch
from benchmarks.compute_slot import compute_slot
from benchmarks.inventory_learning.archive_review import read,sha
from benchmarks.inventory_learning.error_decomposition import save
from benchmarks.joint_belief.inventory_decoder_contracts import tiny_case
from research.selfplay.ordered_inventory import OrderedInventory
from research.selfplay.inventory_decoder import InventoryConstraints,ProposalDeadline
from research.selfplay.inventory_feasibility import analyze_placement
from research.selfplay.budget_belief import BudgetInputs


def run(plan,out):
    torch.set_num_threads(1);torch.set_num_interop_threads(1)
    torch.use_deterministic_algorithms(True)
    generator=torch.Generator().manual_seed(plan['seed'])
    orders=[tuple(range(64)),tuple(reversed(range(64)))]
    orders.extend(tuple(torch.randperm(64,generator=generator).tolist()) for _ in range(2))
    save(out/'orders.json',[list(x) for x in orders])
    cases=prefixes=placements=sampled=feature_rows=causal=deadlines=0
    for hidden in ((58,62,36),(48,49,27),(58,61,28),(57,59,20)):
        hidden=sorted(hidden)
        for side in (True,False):
            for ply in (0,24,100):
                f,fact,labels=tiny_case(hidden,side,ply)
                valid=[]
                for values in itertools.product(range(7),repeat=3):
                    target=labels.clone();target[hidden]=torch.tensor(values)
                    if any(target[i]==1 for i in list(range(8))+list(range(56,64))):continue
                    if not analyze_placement(target.tolist(),fact)['reasons']:valid.append(target)
                assert valid
                for oi,order in enumerate(orders):
                    visiting=[i for i in order if i in hidden]
                    tuples=[tuple(int(v[i]) for i in visiting) for v in valid]
                    for j,square in enumerate(visiting):
                        choices=list(itertools.product(range(7),repeat=j))
                        c=OrderedInventory(f.expand(len(choices),-1,-1,-1),[fact]*len(choices),order)
                        counts=torch.zeros_like(c.base)
                        for k in range(j):counts=c.advance(counts,order.index(visiting[k]),torch.tensor([x[k] for x in choices]))
                        got=c.allowed(order.index(square),counts).tolist()
                        expected=[[any(v[:j+1]==prefix+(token,) for v in tuples) for token in range(7)] for prefix in choices]
                        assert got==expected,(hidden,side,ply,oi,j)
                        prefixes+=len(choices)
                    target=torch.stack(valid);n=len(target)
                    c=OrderedInventory(f.expand(n,-1,-1,-1),[fact]*n,order)
                    masks=c.masks(target);teacher=c.budget_teacher(target)
                    counts=torch.zeros_like(c.base)
                    for step,square in enumerate(order):
                        assert torch.equal(teacher[:,step],c.budget_before(step,counts))
                        counts=c.advance(counts,step,target[:,square]);feature_rows+=n
                    if oi==0:
                        old=InventoryConstraints(f.expand(n,-1,-1,-1),[fact]*n)
                        assert torch.equal(masks,old.masks(target))
                        assert torch.equal(teacher,BudgetInputs(old).teacher(target))
                    for boundary in plan['causalBoundaries']:
                        changed=target.clone();future=list(order[boundary:])
                        changed[:,future]=(changed[:,future]+1)%7
                        assert torch.equal(c.budget_teacher(changed)[:,:boundary+1],teacher[:,:boundary+1])
                        causal+=1
                    count=plan['drawsPerCase']
                    sampled_c=OrderedInventory(f.expand(count,-1,-1,-1),[fact]*count,order)
                    counts=torch.zeros_like(sampled_c.base);tokens=torch.zeros((count,64),dtype=torch.long)
                    for step,square in enumerate(order):
                        allowed=sampled_c.allowed(step,counts);assert allowed.any(-1).all()
                        choice=torch.multinomial(allowed.float(),1,generator=generator).squeeze(-1)
                        tokens[:,square]=choice;counts=sampled_c.advance(counts,step,choice)
                    sampled_c.masks(tokens)
                    for row in tokens.tolist():
                        assert not any(row[i]==1 for i in list(range(8))+list(range(56,64)))
                        assert not analyze_placement(row,fact)['reasons']
                        assert tuple(row[i] for i in visiting) in tuples
                    sampled+=count;placements+=n;cases+=1
                    if side and ply==0:
                        for cutoff in (1,33,65):
                            calls=[0];completed='previous-complete-operation'
                            def clock():
                                calls[0]+=1
                                return 2. if calls[0]>=cutoff else 0.
                            try:completed=c.masks(target,deadline=1,clock=clock)
                            except ProposalDeadline:deadlines+=1
                            else:raise AssertionError('Returned interrupted operation')
                            assert completed=='previous-complete-operation'
    bad_orders=[list(range(63)),list(range(65)),[0]*64,[-1]+list(range(1,64)),[64]+list(range(1,64)),
                [False]+list(range(1,64)),[0.]+list(range(1,64)),'forward']
    for order in bad_orders:
        try:OrderedInventory(f,[fact],order)
        except ValueError:pass
        else:raise AssertionError('Accepted invalid order')
    return dict(passed=True,orders=4,boards=cases,exhaustivePrefixes=prefixes,feasibleEndpointsChecked=placements,
        uniformSyntheticPlacements=sampled,budgetFeatureRows=feature_rows,causalBoundaryChecks=causal,
        deadlineInterruptions=deadlines,invalidOrdersRejected=len(bad_orders),exactForwardMasksAndBudgets=True,
        independentCompletionOracle=True,canonicalCoordinatesPreserved=True,realReplayOpened=False,
        trainedModelOpened=False,newFit=False,modelIntegration=False,strengthEvidence=False)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);a=p.parse_args()
    plan=read(a.plan);out=ROOT/plan['output'];out.mkdir(exist_ok=False);start=time.monotonic()
    def timeout(*_):raise TimeoutError('Ordered inventory qualification wall limit')
    signal.signal(signal.SIGALRM,timeout);signal.alarm(plan['wallSeconds'])
    try:
        with compute_slot(plan['id']):
            for path,digest in plan['hashes'].items():assert sha(ROOT/path)==digest,path
            save(out/'protocol.json',plan);r=run(plan,out)
            for path,digest in plan['hashes'].items():assert sha(ROOT/path)==digest,path
            r.update(checkedAt=datetime.now(timezone.utc).isoformat(),seconds=time.monotonic()-start,sourcePins=len(plan['hashes']))
            save(out/'review.json',r);print(__import__('json').dumps(r,indent=2))
    except BaseException as error:
        save(out/'failure.json',dict(error=repr(error),traceback=traceback.format_exc()));raise
    finally:signal.alarm(0)

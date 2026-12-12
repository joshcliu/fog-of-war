"""Mechanical qualification of a two-order decoder on old fit fixtures only."""
import argparse
from datetime import datetime, timezone
import itertools
import math
from pathlib import Path
import signal
import sys
import time
import traceback

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
import numpy as np
import torch
from benchmarks.compute_slot import compute_slot
from benchmarks.inventory_learning.archive_review import read,sha
from benchmarks.inventory_learning.error_decomposition import save
from benchmarks.inventory_learning.data import facts_from_private
from benchmarks.inventory_learning.budget_qualification import CountClock
from benchmarks.joint_belief.inventory_decoder_contracts import tiny_case
from research.selfplay.budget_belief import BudgetBelief
from research.selfplay.inventory_decoder import InventoryConstraints,ProposalDeadline
from research.selfplay.inventory_feasibility import analyze_placement
from research.selfplay.ordered_inventory import OrderedInventory
from research.selfplay.ordered_belief import OrderedBudgetBelief,FORWARD,REVERSE


def independent_features(feature,fact,target,order):
    flat=np.asarray(feature).reshape(23,64)
    hidden=~flat[12].astype(bool)
    known=[next((j+1 for j in range(6) if flat[6+j,i]),0) for i in range(64)]
    def category(token,color):return (0,0,1,2+color,4,5,6)[token]
    base=[0]*7
    for piece,color in fact.captures:base[category('pnbrqk'.index(piece)+1,color^int(not fact.side))]+=1
    for i,token in enumerate(known):
        if token:base[category(token,(i//8+i%8)%2)]+=1
    forbidden,mandatory=set(),set()
    for i in np.flatnonzero(flat[0]):
        i=int(i);rank,file=divmod(i,8);forward=i+8
        if hidden[forward]:mandatory.add(forward)
        if rank==1 and not hidden[forward] and not known[forward] and not flat[:6,forward].any() and hidden[i+16]:mandatory.add(i+16)
        for offset in (-1,1):
            if 0<=file+offset<8 and hidden[forward+offset]:forbidden.add(forward+offset)
    lower=[max(0,8-fact.enemy_moves//5),2,1,1,2,1,1];upper=[8,16,16,16,16,16,1]
    total=fact.enemy_total-sum(v>0 for v in known);counts=[0]*7;rows=[]
    subsets=((0,),(1,),(2,),(0,1),(0,2),(1,2),(0,1,2))
    for step,i in enumerate(order):
        combined=[b+c for b,c in zip(base,counts)]
        available=[j for j in order[step:] if hidden[j] and j not in forbidden]
        must=[j for j in order[step:] if j in mandatory]
        def accepts(j,subset):
            allowed=(0<j//8<7,(j//8+j%8)%2==0,(j//8+j%8)%2==1)
            return any(allowed[k] for k in subset)
        cap=[sum(accepts(j,s) for j in available) for s in subsets]
        mcap=[sum(accepts(j,s) for j in must) for s in subsets]
        rows.append([max(0,a-b)/16 for a,b in zip(lower,combined)]+[(a-b)/16 for a,b in zip(upper,combined)]
            +[(total-sum(counts))/16]+[x/64 for x in cap+mcap]+[len(must)/64])
        if hidden[i] and target[i]>0:counts[category(int(target[i]),(i//8+i%8)%2)]+=1
    return np.asarray(rows,dtype=np.float32)


def synthetic(model,plan):
    summaries=[]
    for side in (True,False):
        f,fact,original=tiny_case([36,58,62],side,100);endpoints=[]
        for values in itertools.product(range(7),repeat=3):
            t=original.clone();t[[36,58,62]]=torch.tensor(values)
            if any(t[i]==1 for i in list(range(8))+list(range(56,64))):continue
            if not analyze_placement(t.tolist(),fact)['reasons']:endpoints.append(t)
        targets=torch.stack(endpoints);n=len(targets);features=f.expand(n,-1,-1,-1);facts=[fact]*n
        h,z=model.sequence(f[None]);h=h[-1].expand(n,-1);z=z[-1].expand(n,-1,-1)
        probabilities=[]
        for order in (FORWARD,REVERSE):
            lp=model.log_prob(h,z,targets,OrderedInventory(features,facts,order))
            assert abs(float(lp.detach().exp().sum())-1)<plan['tolerance']
            probabilities.append(lp)
        mixed=model.mixture_log_prob(h,z,targets,features,facts)
        oracle=(probabilities[0].exp()+probabilities[1].exp())/2
        assert torch.allclose(mixed.exp(),oracle,atol=plan['tolerance'],rtol=0)
        assert abs(float(mixed.detach().exp().sum())-1)<plan['tolerance']
        loss=-mixed[:1].mean();model.zero_grad(set_to_none=True);loss.backward()
        assert all(p.grad is not None and torch.isfinite(p.grad).all() for p in model.parameters())
        assert float(model.budget_projection.weight.grad.norm())>0
        summaries.append(dict(side=side,endpoints=n,forwardSum=float(probabilities[0].detach().exp().sum()),
            reverseSum=float(probabilities[1].detach().exp().sum()),mixtureSum=float(mixed.detach().exp().sum()),finiteGradients=True))
    model.zero_grad(set_to_none=True)
    return summaries


def run(plan,out):
    torch.set_num_threads(1);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True)
    torch.manual_seed(plan['seed']);model=OrderedBudgetBelief().eval()
    torch.manual_seed(plan['seed']);old=BudgetBelief().eval()
    assert model.state_dict().keys()==old.state_dict().keys()
    assert all(torch.equal(v,old.state_dict()[k]) for k,v in model.state_dict().items())
    original_state={k:v.clone() for k,v in model.state_dict().items()}
    save(out/'synthetic.json',synthetic(model,plan))
    decisions=generated=causal=deadline_checks=feature_rows=0;max_score=0.;max_logit=0.;directions=[0,0]
    for row in plan['streams']:
        assert sha(ROOT/row['path'])==row['sha256']
        with np.load(ROOT/row['path'],allow_pickle=False) as d:private={k:d[k] for k in d.files}
        features=torch.tensor(private['features'],dtype=torch.float32)[:,None]
        targets=torch.tensor(private['targets'],dtype=torch.long);steps=private['decisions'];facts=facts_from_private(private,row['side'])
        with torch.no_grad():
            h,z=model.sequence(features);h,z=h[steps,0],z[steps,0];f=features[steps,0]
            for order in (FORWARD,REVERSE):
                c=OrderedInventory(f,facts,order)
                oracle=np.stack([independent_features(private['features'][ply],fact,t,order) for ply,fact,t in zip(steps,facts,private['targets'])])
                assert np.array_equal(c.budget_teacher(targets).numpy(),oracle);feature_rows+=len(targets)*64
                raw=model.teacher_logits(h,z,targets,constraints=c)
                # Independent one-token decoder traversal from canonical coordinates.
                context=model._contexts(h,z);state=h[None];previous=torch.full((len(h),),7,dtype=torch.long);counts=torch.zeros_like(c.base)
                seq=torch.empty_like(raw)
                for step,square in enumerate(order):
                    inp=torch.cat((context[:,square],model.token(previous)),-1)+model.budget_projection(c.budget_before(step,counts))
                    encoded,state=model.decoder(inp[:,None],state);seq[:,square]=model.output(encoded[:,0])
                    previous=targets[:,square];counts=c.advance(counts,step,previous)
                error=float((seq-raw).abs().max());max_logit=max(max_logit,error);assert error<=plan['tolerance']
                if order==FORWARD:
                    old_c=InventoryConstraints(f,facts)
                    assert torch.equal(raw,old.teacher_logits(h,z,targets,constraints=old_c,use_budget=True))
                    assert torch.equal(model.log_prob(h,z,targets,c),old.log_prob(h,z,targets,old_c,use_budget=True))
                for boundary in plan['causalBoundaries']:
                    changed=targets.clone();changed[:,list(order[boundary:])]=(changed[:,list(order[boundary:])]+1)%7
                    alternate=model.teacher_logits(h,z,changed,constraints=c)
                    assert torch.equal(alternate[:,list(order[:boundary+1])],raw[:,list(order[:boundary+1])]);causal+=len(targets)
                n=plan['drawsPerStream'];index=len(h)//2
                sh=h[index:index+1].expand(n,-1);sz=z[index:index+1].expand(n,-1,-1);sf=f[index:index+1].expand(n,-1,-1,-1);sfa=[facts[index]]*n
                sc=OrderedInventory(sf,sfa,order);g=torch.Generator().manual_seed(plan['seed']+len(directions)+generated)
                seed=g.initial_seed();tokens,logs=model.sample(sh,sz,sc,generator=g)
                rescored=model.log_prob(sh,sz,tokens,sc);error=float((logs-rescored).abs().max());max_score=max(error,max_score);assert error<=plan['scoreTolerance']
                if order==FORWARD:
                    oc=InventoryConstraints(sf,sfa);old_tokens,old_logs=old.sample(sh,sz,oc,use_budget=True,generator=torch.Generator().manual_seed(seed))
                    assert torch.equal(tokens,old_tokens);assert torch.allclose(logs,old_logs,atol=plan['scoreTolerance'],rtol=0)
                generated+=n
            mt,ml,md=model.sample_mixture(sh,sz,sf,sfa,generator=torch.Generator().manual_seed(plan['seed']+generated))
            assert torch.allclose(ml,model.mixture_log_prob(sh,sz,mt,sf,sfa),atol=plan['scoreTolerance'],rtol=0)
            for token in mt.tolist():assert not analyze_placement(token,sfa[0])['reasons']
            for direction in (0,1):directions[direction]+=int((md==direction).sum())
            generated+=n;decisions+=len(targets)
            for cutoff in (1,33,68,100,202,268,271):
                completed='prior-complete-policy'
                try:completed=model.sample_mixture(sh,sz,sf,sfa,generator=torch.Generator().manual_seed(plan['seed']),deadline=.5,clock=CountClock(cutoff))
                except ProposalDeadline:deadline_checks+=1
                else:raise AssertionError(('Interrupted operation returned',cutoff))
                assert completed=='prior-complete-policy'
    assert all(torch.equal(v,original_state[k]) for k,v in model.state_dict().items())
    assert all(x>0 for x in directions)
    return dict(passed=True,privateDecisions=decisions,orderedBudgetFeatureRows=feature_rows,generatedPlacements=generated,
        causalChecks=causal,deadlineInterruptions=deadline_checks,directionCounts=directions,maxSequentialLogitError=max_logit,
        maxGenerationScoreError=max_score,exactForwardParity=True,independentFeatures=True,normalizedMixture=True,
        inferenceAcceptsTargets=False,trainedCheckpointOpened=False,optimizerSteps=0,modelIntegration=False,strengthEvidence=False)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);a=p.parse_args();plan=read(a.plan)
    out=ROOT/plan['output'];out.mkdir(exist_ok=False);start=time.monotonic()
    def timeout(*_):raise TimeoutError('Ordered model qualification wall limit')
    signal.signal(signal.SIGALRM,timeout);signal.alarm(plan['wallSeconds'])
    try:
        with compute_slot(plan['id']):
            for path,digest in plan['hashes'].items():assert sha(ROOT/path)==digest,path
            save(out/'protocol.json',plan);result=run(plan,out)
            for path,digest in plan['hashes'].items():assert sha(ROOT/path)==digest,path
            result.update(checkedAt=datetime.now(timezone.utc).isoformat(),seconds=time.monotonic()-start,sourcePins=len(plan['hashes']))
            save(out/'review.json',result);print(__import__('json').dumps(result,indent=2))
    except BaseException as error:
        save(out/'failure.json',dict(error=repr(error),traceback=traceback.format_exc()));raise
    finally:signal.alarm(0)

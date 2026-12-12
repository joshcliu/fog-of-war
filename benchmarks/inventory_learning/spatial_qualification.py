"""Private-only spatial attention mechanics on old training fixtures."""
from copy import deepcopy
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
import numpy as np
import torch
from benchmarks.inventory_learning import budget_qualification_v3 as parent
from benchmarks.inventory_learning.data import facts_from_private
from benchmarks.joint_belief.fit import setup
from research.selfplay.budget_belief import BudgetBelief
from research.selfplay.spatial_belief import SpatialBelief
from research.selfplay.inventory_decoder import InventoryConstraints, ProposalDeadline


def context_oracle(model, hidden, spatial):
    """Float64 per-head contractions, independent of the Torch batch layout."""
    base = BudgetBelief._contexts(model, hidden, spatial).detach().double().numpy()
    weights = {k:v.detach().double().numpy() for k,v in model.state_dict().items()}
    private = base[:, :, model.memory_size:]
    q = np.einsum('bsi,ji->bsj', base, weights['context_query.weight'])
    k = np.einsum('bsi,ji->bsj', private, weights['context_key.weight'])
    v = np.einsum('bsi,ji->bsj', private, weights['context_value.weight'])
    attended = np.empty_like(q)
    for batch in range(len(base)):
        for head in range(2):
            part = slice(16*head, 16*(head+1))
            score = np.einsum('sd,td->st', q[batch,:,part], k[batch,:,part])/4
            probability = np.exp(score-score.max(1, keepdims=True))
            probability /= probability.sum(1, keepdims=True)
            attended[batch,:,part] = np.einsum('st,td->sd', probability, v[batch,:,part])
    result = base.copy()
    result[:,:,model.memory_size:model.memory_size+16] += np.einsum('bsi,ji->bsj', attended, weights['context_output.weight'])
    return result


def run(plan, output):
    setup();torch.manual_seed(plan['seed'])
    model = SpatialBelief(attention_enabled=True).eval()
    torch.manual_seed(plan['seed']);baseline = BudgetBelief().eval()
    assert all(torch.equal(v, model.state_dict()[k]) for k,v in baseline.state_dict().items())
    assert SpatialBelief().attention_enabled is False
    disabled = deepcopy(model);disabled.attention_enabled = False
    zero = deepcopy(model)
    with torch.no_grad():zero.context_output.weight.zero_()
    synthetic = parent.synthetic(model, plan['seed'], plan['tolerance'])
    parent.save(output/'synthetic.json', synthetic)
    decisions=causal=draws=interruptions=0
    context_error=likelihood_error=causal_error=0.
    effects=[];timings=[];arrays={}
    rng=torch.Generator().manual_seed(plan['seed']+1)
    for number,row in enumerate(plan['streams']):
        assert parent.sha(ROOT/row['path'])==row['sha256']
        with np.load(ROOT/row['path'],allow_pickle=False) as data:stream={k:data[k] for k in data.files}
        f=torch.tensor(stream['features'],dtype=torch.float32)[:,None]
        steps=stream['decisions'];targets=torch.tensor(stream['targets'],dtype=torch.long)
        facts=facts_from_private(stream,row['side'])
        with torch.no_grad():
            h,z=model.sequence(f);hh,zz=h[steps,0],z[steps,0]
            c=InventoryConstraints(f[steps,0],facts)
            assert np.array_equal(c.masks(targets).numpy(),stream['inventory_masks'])
            expected=baseline.teacher_logits(hh,zz,targets,constraints=c,use_budget=True)
            for control in (disabled,zero):
                assert torch.equal(control.teacher_logits(hh,zz,targets,constraints=c,use_budget=True),expected)
            actual=model.teacher_logits(hh,zz,targets,constraints=c,use_budget=True)
            for boundary in plan['causalBoundaries']:
                changed=targets.clone();changed[:,boundary:]=(changed[:,boundary:]+1)%7
                after=model.teacher_logits(hh,zz,changed,constraints=c,use_budget=True)
                error=float((after[:,:boundary+1]-actual[:,:boundary+1]).abs().max())
                causal_error=max(causal_error,error);assert error<=plan['tolerance'];causal+=len(targets)
            count=min(3,len(hh));contexts=model._contexts(hh[:count],zz[:count])
            reference=context_oracle(model,hh[:count],zz[:count])
            context_error=max(context_error,float(np.max(np.abs(contexts.numpy()-reference))))
            assert context_error<=plan['tolerance']
            reverse=model._contexts(hh[:count].flip(0),zz[:count].flip(0)).flip(0)
            torch.testing.assert_close(reverse,contexts,atol=plan['tolerance'],rtol=0)
            # A remote encoded private square must affect a query without
            # changing that query's local patch or compressed history.
            changed=zz[:1].clone();changed[:,63,0]+=.5
            effect=float((model._contexts(hh[:1],changed)[:,0]-model._contexts(hh[:1],zz[:1])[:,0]).abs().max())
            assert effect>1e-8;effects.append(effect)
            assert torch.equal(disabled._contexts(hh[:1],changed)[:,0],disabled._contexts(hh[:1],zz[:1])[:,0])
            middle=len(steps)//2;ply=int(steps[middle]);size=plan['drawsPerStream']
            many=InventoryConstraints(f[ply].expand(size,-1,-1,-1),[facts[middle]]*size)
            sh,sz=h[ply].expand(size,-1),z[ply].expand(size,-1,-1)
            saved=rng.get_state();a,la=baseline.sample(sh,sz,many,use_budget=True,generator=rng)
            for control in (disabled,zero):
                rng.set_state(saved);b,lb=control.sample(sh,sz,many,use_budget=True,generator=rng)
                assert torch.equal(a,b) and torch.equal(la,lb)
            start=time.perf_counter();tokens,ll=model.sample(sh,sz,many,use_budget=True,generator=rng)
            timings.append(time.perf_counter()-start)
            replay=model.log_prob(sh,sz,tokens,many,use_budget=True)
            likelihood_error=max(likelihood_error,float((replay-ll).abs().max()))
            assert likelihood_error<=plan['scoreTolerance']
            for cutoff in (1,2,33,66):
                result='previous-complete-policy'
                try:result=model.sample(sh,sz,many,use_budget=True,deadline=1.,clock=parent.CountClock(cutoff))
                except ProposalDeadline:interruptions+=1
                else:raise AssertionError('Deadline returned a partial proposal')
                assert result=='previous-complete-policy'
            arrays[str(number)+'-tokens']=tokens.numpy();arrays[str(number)+'-likelihood']=ll.numpy()
            decisions+=len(targets);draws+=len(tokens)
        parent.save(output/f'stream-{number:02d}.json',dict(game=row['game'],side=row['side'],decisions=len(targets),selectedPly=ply,draws=size,passed=True))
    assert decisions==plan['expectedDecisions']
    with (output/'proposals.npz').open('xb') as file:np.savez_compressed(file,**arrays)
    with (output/'untrained.pt').open('xb') as file:torch.save(model.state_dict(),file)
    return dict(passed=True,synthetic=synthetic,decisions=decisions,causalComparisons=causal,
        generatedProposals=draws,defaultOffExactParity=True,zeroOutputExactParity=True,
        maximumIndependentContextError=context_error,maximumCausalLogitError=causal_error,
        maximumSampleTeacherLikelihoodError=likelihood_error,batchPermutationPassed=True,
        minimumNonlocalPrivateResponse=min(effects),completeDeadlineChecks=interruptions,
        generationP95Seconds=float(np.quantile(timings,.95)),timingsInformational=True,
        savedProposalsSha256=parent.sha(output/'proposals.npz'),untrainedWeightsSha256=parent.sha(output/'untrained.pt'),
        trainedWeightsUsed=False,heldoutDataUsed=False,optimizerSteps=0,botIntegration=False,strengthClaim=False)


if __name__=='__main__':
    parent.run=run
    parent.main()

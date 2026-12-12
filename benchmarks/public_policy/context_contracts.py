"""Exact input/masking contracts and fixed CPU/CUDA parity for all four arms."""
from copy import deepcopy
import torch
from benchmarks.public_policy.learning_data import arrays
from benchmarks.public_policy.foundation_review import synthetic_controls
from research.short_context_policy import ARMS, FIELDS, model, feature, private_arrays


def run(seed, rows):
    reports=[]
    for architecture in ('small','attention'):
        torch.manual_seed(seed);control=model(architecture+'-clock')
        short=model(architecture+'-short');short.load_state_dict(control.state_dict())
        for row in rows[:32]:
            f=row['features'];x=arrays([row]);expected=[v.clone() for v in x];expected[0][:,18]=0
            with torch.no_grad():
                p=short(*x);assert torch.equal(p,control(*expected))
                assert torch.equal(p,short(*private_arrays([{k:f[k] for k in FIELDS}])))
                changed=deepcopy(f);changed.update(clock=599.,memory='q'*64,ages=[128]*64,previousView='!'*64)
                assert torch.equal(p,short(*arrays([{'features':changed}])))
                permutation=torch.arange(x[1].shape[1]-1,-1,-1)
                other=short(x[0],x[1][:,permutation],x[2][:,permutation],x[3][:,permutation])
                assert torch.allclose(p[:,permutation],other,atol=1e-6,rtol=0)
                assert torch.isfinite(p).all() and (p>0).all()
            for forbidden in ('board','clock','result','history'):
                try:feature(dict({k:f[k] for k in FIELDS},**{forbidden:'forbidden'}))
                except ValueError:pass
                else:raise AssertionError(forbidden)
        for clock in (True,False):
            arm=architecture+('-clock' if clock else '-short');net=model(arm);x=arrays(rows[:8]);p=net(*x)
            loss=-p[:,0].log().mean();loss.backward()
            assert all(p.grad is not None and torch.isfinite(p.grad).all() for p in net.parameters())
            if not clock:
                grad=net.encoder[0].weight.grad if architecture=='small' else net.input.weight.grad
                assert torch.count_nonzero(grad[:,18])==0
            gpu=model(arm).cuda();gpu.load_state_dict(net.state_dict());gp=gpu(*(v.cuda() for v in x))
            assert torch.allclose(gp.cpu(),p,atol=1e-5,rtol=1e-5)
            (-gp[:,0].log().mean()).backward();maximum=0.
            for a,b in zip(net.parameters(),gpu.parameters()):
                maximum=max(maximum,float((a.grad-b.grad.cpu()).abs().max()))
                assert torch.allclose(a.grad,b.grad.cpu(),atol=2e-5,rtol=2e-4)
            reports.append(dict(arm=arm,passed=True,maximumGradientDiscrepancy=maximum,parameters=sum(p.numel() for p in net.parameters())))
            del gpu
    return dict(passed=True,rowsChecked=32,arms=reports,ruleFixtures=synthetic_controls())

"""Apply the frozen trained logit corrections to the *native* prior exactly at zero."""
import threading
import torch
from torch import nn


def anchor(prior,legal,delta):
    # expm1(0)=0 is exact. Form a difference around the native float baseline
    # before introducing the neural change; a zero network does zero arithmetic
    # to the baseline. The input normalization affects only the weighted mean.
    p=prior.double()
    d=delta.double().expm1()
    avg=(p*d).sum(-1,keepdim=True)/p.sum(-1,keepdim=True)
    n=legal.sum(-1,keepdim=True)
    stock=.9*prior+(.1/n)*legal
    correction=.9*p*(d-avg)/(1.+avg)
    return (stock.double()+correction).float().masked_fill(~legal,0.)


class AnchoredNetwork(nn.Module):
    def __init__(self,frozen):
        super().__init__()
        self.frozen=frozen
        self._last=threading.local()
        self._lock=threading.Lock()
        self.telemetry={"batches":0,"parents":0,"max_prior_sum_error":0.,"max_difference_from_training_forward":0.}
        self._hook=self.frozen.score.register_forward_hook(self._score_output)

    def _score_output(self,module,inputs,output):
        self._last.delta=2*output.squeeze(-1).tanh()

    def forward(self,x,previous,moves,prior,legal):
        # Run the immutable model, including its original head and bounded
        # activation, and audit its original softmax against the anchored port.
        original=self.frozen(x,previous,moves,prior,legal)
        delta=self._last.delta
        del self._last.delta
        adjusted=anchor(prior,legal,delta)
        largest=float((original-adjusted).abs().max())
        drift=float((prior.double().sum(-1)-1.).abs().max())
        if not torch.isfinite(adjusted).all() or largest>2e-5:
            raise RuntimeError(f"Anchored port materially departs from trained probabilities: {largest}")
        with self._lock:
            self.telemetry["batches"]+=1
            self.telemetry["parents"]+=len(x)
            self.telemetry["max_prior_sum_error"]=max(drift,self.telemetry["max_prior_sum_error"])
            self.telemetry["max_difference_from_training_forward"]=max(largest,self.telemetry["max_difference_from_training_forward"])
        return adjusted


def self_check():
    # Deliberately include imperfect sums and padding, including the observed
    # dominant prior from the v2 mechanical preflight. No game labels are used.
    p=torch.tensor([[.888911426,.1,.01108871,0.],[.05,.25,.2,.5]],dtype=torch.float32)
    legal=p>0
    zero=torch.zeros_like(p)
    native=(.9*p+(.1/legal.sum(-1,keepdim=True))*legal)
    if not torch.equal(anchor(p,legal,zero),native):
        raise AssertionError("Zero model must be the native float prior bit for bit")
    d=torch.tensor([[.7,-.8,.2,1.],[-1.8,1.6,-.3,0.]],dtype=torch.float32)
    q=anchor(p,legal,d).double()
    expected=.9*p.double().sum(-1,keepdim=True)*((p.double().clamp_min(1e-30).log()+d.double())
            .masked_fill(~legal,-torch.inf)).softmax(-1)+(.1/legal.sum(-1,keepdim=True))*legal
    if not torch.allclose(q,expected,atol=1e-7,rtol=0.) or torch.any(q[~legal]!=0):
        raise AssertionError("Anchored residual disagrees with normalized exponential reweighting")
    if not torch.allclose(q.sum(-1),native.double().sum(-1),atol=1e-7,rtol=0.):
        raise AssertionError("Adapter changed the native reference total")

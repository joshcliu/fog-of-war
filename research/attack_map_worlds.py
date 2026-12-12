"""Fit a common distribution over compatible worlds to private attack probabilities."""
import numpy as np

def match(features,target,penalty=.025):
    a=np.asarray(features,dtype=np.float64)
    t=np.asarray(target,dtype=np.float64)
    n,d=a.shape
    if not n or d!=len(t) or not np.all((t>=0)&(t<=1)):
        raise ValueError("Invalid world features or targets")
    w=np.full(n,1/n)
    if n==1:
        return w,0.
    # Columns span exactly the sum-zero direction subspace of the simplex.
    basis=np.vstack((np.eye(n-1),-np.ones(n-1)))
    curvature=2*(a@a.T)/d
    def objective(weights):
        return np.mean((weights@a-t)**2)+penalty*np.dot(weights,np.log(n*weights))
    for _ in range(100):
        gradient=2*a@(w@a-t)/d+penalty*(np.log(n*w)+1)
        gap=float(w@gradient-gradient.min())
        if gap<1e-8:
            return w,gap
        reduced=basis.T@(curvature+np.diag(penalty/w))@basis
        step=-basis@np.linalg.solve(reduced,basis.T@gradient)
        falling=step<0
        alpha=min(1.,.99*float(np.min(-w[falling]/step[falling]))) if np.any(falling) else 1.
        value=objective(w)
        while alpha>1e-12 and objective(w+alpha*step)>value+1e-4*alpha*(gradient@step):
            alpha*=.5
        w+=alpha*step
        assert np.all(w>0) and abs(w.sum()-1)<1e-10
    raise RuntimeError("Attack probability fit did not converge")

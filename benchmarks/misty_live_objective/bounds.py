"""Root-only matrix witnesses; fixed continuations, never full-game safety."""
import math


def optimize(matrix,alpha,steps=20000):
    import numpy as np
    a=np.asarray(matrix,dtype=float);prior=np.asarray(alpha,dtype=float)
    if a.ndim!=2 or min(a.shape)==0 or not np.isfinite(a).all():raise ValueError('Finite matrix required')
    if prior.shape!=(a.shape[0],) or not np.isfinite(prior).all() or (prior<0).any() or abs(prior.sum()-1)>1e-8:
        raise ValueError('Normalized world weights required')
    if not isinstance(steps,int) or steps<1:raise ValueError('Positive iteration budget required')
    def dist(r):
        s=r.sum()
        return r/s if s>0 else np.ones_like(r)/len(r)
    n,m=a.shape
    # Simultaneous RM+ on two small finite games. Returned primal/dual witnesses
    # bound the value regardless of convergence; no exact-optimum claim.
    rx=np.zeros(m);ry=np.zeros(n);sumx=np.zeros(m);sumy=np.zeros(n)
    qx=np.zeros(m);follow=np.zeros(n);leave=np.zeros(n);qsumx=np.zeros(m);qsumy=np.zeros(n)
    for _ in range(steps):
        x=dist(rx);y=dist(ry);vx=a.T@y;vy=-(a@x)
        rx=np.maximum(0.,rx+vx-x@vx);ry=np.maximum(0.,ry+vy-y@vy)
        sumx+=x;sumy+=y
        z=dist(qx);denom=follow+leave
        f=np.divide(follow,denom,out=np.full(n,.5),where=denom>0)
        qy=prior*f;utility=-(a@z);node=f*utility
        qv=a.T@qy
        qx=np.maximum(0.,qx+qv-z@qv)
        follow=np.maximum(0.,follow+utility-node);leave=np.maximum(0.,leave-node)
        qsumx+=z;qsumy+=qy
    x=sumx/steps;y=sumy/steps;z=qsumx/steps;w=qsumy/steps
    # Normalize tiny accumulation drift; keep dual Resolve weights in its box.
    x/=x.sum();y/=y.sum();z/=z.sum();w=np.minimum(prior,np.maximum(0.,w))
    low=float(np.min(a@x));high=float(np.max(a.T@y))
    qlow=float(prior@np.minimum(a@z,0.));qhigh=float(np.max(a.T@w))
    assert low<=high+1e-10 and qlow<=qhigh+1e-10
    return dict(maxmargin=dict(lower=low,upper=high,gap=high-low,ourWitness=x.tolist(),worldWitness=y.tolist()),
        resolve=dict(lower=qlow,upper=qhigh,gap=qhigh-qlow,ourWitness=z.tolist(),followWeightWitness=w.tolist()),
        iterations=steps,fixedContinuationOnly=True,actualGameSafetyCertified=False)


def analyze(snapshot):
    values=snapshot['ourActionValues'];gifts=snapshot['opponentAlternateValues']
    matrix=[[v+g for v in row] for row,g in zip(values,gifts,strict=True)]
    p=snapshot['policy'];alpha=snapshot['alpha']
    if not p or not all(math.isfinite(v) and v>=0 for v in p) or abs(sum(p)-1)>1e-8:
        raise ValueError('Finite normalized current policy required')
    margins=[sum(v*x for v,x in zip(row,p,strict=True)) for row in matrix]
    result=optimize(matrix,alpha)
    mm=result['maxmargin'];rr=result['resolve']
    result.update(currentWorstMargin=min(margins),currentResolveValue=sum(w*min(v,0.) for w,v in zip(alpha,margins,strict=True)),
        classification=('nonnegative-root-witness' if mm['lower']>=1e-4 else
                        'no-nonnegative-root-policy' if mm['upper']<=-1e-4 else 'unresolved-near-boundary'),
        currentTopProbability=max(p))
    result['resolveWitnessImprovement']=rr['lower']-result['currentResolveValue']
    result['objectiveIgnoresSeverityBoost']=True
    return result


def contracts():
    rows=[]
    for matrix,value in [([[1.,-1.],[-1.,1.]],0.),([[1.,2.],[3.,4.]],2.),
                         ([[-2.,-3.],[-1.,-4.]],-2.),([[.2,.2],[.7,.7]],.2),
                         ([[0.,-1.,1.],[1.,0.,-1.],[-1.,1.,0.]],0.)]:
        r=optimize(matrix,[1/len(matrix)]*len(matrix),10000);b=r['maxmargin']
        assert b['lower']<=value+1e-8 and b['upper']>=value-1e-8 and b['gap']<.05
        rows.append(dict(value=value,bounds=r))
    # A different objective: Resolve can ignore an unrepairable world.
    r=optimize([[-1.,-1.],[1.,-.5]],[.5,.5],10000)['resolve']
    assert r['lower']<=-.5+1e-8 and r['upper']>=-.5-1e-8 and r['gap']<.05
    invalid=0
    for matrix,alpha in [([],[]),([[float('nan')]],[1.]),([[0.]],[.5]),([[0.,1.]],[-1.])]:
        try:optimize(matrix,alpha,10)
        except ValueError:invalid+=1
        else:raise AssertionError('Invalid bound input accepted')
    assert invalid==4
    return dict(passed=True,knownGames=rows,resolveKnownValue=r,invalidInputsRejected=invalid)

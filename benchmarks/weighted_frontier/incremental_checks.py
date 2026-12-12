"""Check every boundary via componentwise domination and mass accounting.

If 0<=a_i<=t_i, C=sum(a), Z=sum(t), and C<=Z<=C+U, the final posterior is
(C*Q+(Z-C)*R)/Z. Thus TV(Q,P)<=(Z-C)/Z<=U/(C+U). Checking each changed
entry preserves the premise without enumerating every unchanged entry again.
Full independent oracle comparisons and explicit TV checks supplement this.
"""
import math
from benchmarks.weighted_belief import reference as ref


class Oracle:
    def __init__(self,tables,tol=1e-10):
        self.tables=tables;self.totals=[math.fsum(t.values()) for t in tables]
        self.current={};self.total=0.;self.previous=None;self.tol=tol
        self.records=0;self.changed=0;self.full_checks=0;self.maximum_tv=0.

    def accept(self,row):
        depth=row['stats']['events'];scale=row['scale'];target=self.tables[depth]
        z=self.totals[depth]*scale;b=row['bounds'];eps=self.tol*max(z,b['upper'],1e-300)
        assert math.isfinite(scale) and scale>0
        if row['replaceRows']:self.current={};self.total=0.
        elif self.previous is not None:
            assert depth==self.previous['stats']['events']
            assert scale>=self.previous['scale'],'shrunk oracle requires a full readout reset'
        seen=set();deltas=[]
        for fen,reps,mass in row['deltaRows']:
            key=(fen,reps);assert key not in seen;seen.add(key)
            assert math.isfinite(mass) and mass>0 and key in target
            assert mass<=target[key]*scale+eps,('partial component exceeds final mass',key)
            prior=self.current.get(key,0.);assert mass+eps>=prior
            deltas.append(mass-prior);self.current[key]=mass
        self.total+=math.fsum(deltas);self.changed+=len(seen)
        c=self.total
        assert len(self.current)==row['stats']['current'],'delta omitted or lost a current state'
        assert all(math.isfinite(x) for x in b.values())
        assert c>=-eps and b['unresolved']>=0
        assert abs(c-b['current'])<=eps,('independent current sum',c,b)
        assert abs(c+b['unresolved']-b['upper'])<=eps
        assert c<=z+eps and z<=b['upper']+eps,('likelihood envelope',c,z,b)
        expected=b['unresolved']/b['upper'] if b['upper'] else -1
        assert abs(expected-b['distanceBound'])<=self.tol
        if self.previous is not None and not row['reset']:
            a=self.previous['bounds'];e=self.tol*max(a['upper'],b['upper'],1e-300)
            assert b['current']+e>=a['current'] and b['upper']<=a['upper']+e
            if min(a['distanceBound'],b['distanceBound'])>=0:assert b['distanceBound']<=a['distanceBound']+self.tol
        if row['explicitTV']:
            if c>0:
                tv=.5*math.fsum(abs(self.current.get(k,0)/c-v*scale/z) for k,v in target.items())
                assert tv<=b['distanceBound']+self.tol;self.maximum_tv=max(self.maximum_tv,tv)
            if not row['stats']['pending']:
                ref.compare(self.current,{k:v*scale for k,v in target.items()},self.tol)
                assert b['unresolved']==0
            self.full_checks+=1
        if not row['stats']['pending']:assert row['explicitTV']
        self.records+=1;self.previous=row

    def compare_native_snapshot(self,actual):
        ref.compare(actual,self.current,self.tol)

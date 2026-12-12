"""Saved proof/trajectory audit conditional on recorded source partitions.

Unlike the small-case qualification this does not enumerate the full late-game
posterior. All certificate dependencies and removals are checked; independently
replay a predeclared subset of newly sampled paths and carried paths each turn.
"""
import math
from collections import defaultdict
from benchmarks.proof_sampler_repair import reference as ref
from benchmarks.persistent_bridge.history_review import trace as ordinary_trace


def close(a,b):
    assert math.isclose(a,b,rel_tol=1e-9,abs_tol=1e-11),(a,b)


def trace(row,case,endpoint,odds,head,cache,proofs):
    part=row['source'];fen=part['fen'];reps=part['repetitions'];depth=part['depth']
    assert row['targetDepth']==endpoint and depth==row['originDepth']<=row['sourceEndpoint']<=endpoint
    assert row['upper']>0 and 0<part['mass']<=row['upper']*(1+1e-9)
    assert len(row['proofSteps'])==len(row['factors']) and row['proofCount']<=len(proofs)
    logw=row['sourceLogEvidence']+math.log(row['upper']);used=0;factors=[];zero=False
    for step in row['proofSteps']:
        assert step['depth']==depth and depth<endpoint
        if step['early'] is not None:
            assert not step['excluded'];p=proofs[step['early']]
            ref.same_state(p,fen,reps,depth)
            assert p['required']<=endpoint and p['id']<row['proofCount'];z=0.
        else:
            remaining=part['remaining'] if used==0 and part['kind']==2 else None
            options,_=ref.choices(fen,reps,case['events'][depth],case['side']=='white',1,odds,head,remaining,cache)
            exclusions=dict(step['excluded']);assert len(exclusions)==len(step['excluded'])
            for action,pid in exclusions.items():
                assert action in options and pid<row['proofCount'];p=proofs[pid];f,r,_=options[action]
                ref.same_state(p,f,r,depth+1);assert p['required']<=endpoint
            options={a:v for a,v in options.items() if a not in exclusions};z=math.fsum(v[2] for v in options.values())
        factors.append(z)
        if z==0:zero=True;break
        action=row['actions'][used];assert action in options
        fen,reps,_=options[action];depth+=1;used+=1;logw+=math.log(z)
    assert used==len(row['actions']) and len(factors)==len(row['factors'])
    assert (fen,reps,depth)==(row['fen'],row['repetitions'],row['depth'])
    for a,b in zip(factors,row['factors']):close(a,b)
    if zero:assert row['globalLogWeight'] is None and row['weight']==0
    else:
        assert depth==endpoint;close(row['globalLogWeight'],logw)
        close(row['weight'],row['upper']*math.prod(factors))


class ProofAudit:
    def __init__(self,proofs,removals,case,odds,head,enabled):
        self.proofs=proofs;self.removals=removals;self.case=case;self.odds=odds;self.head=head;self.enabled=enabled
        self.cache={};self.bases={};self.deleted={};self.removal_cursor=0;self.candidates={};self.last_proof_count=0
        if enabled:ref.audit_proofs(proofs,dict(case,side=case['side']=='white'),1,odds,head)
        else:assert not proofs and not removals
        self.removal_mass=defaultdict(float);self.seen=0;self.paths=0

    def arithmetic(self,row,endpoint):
        self.seen+=1
        if not self.enabled:return
        assert row['targetDepth']==endpoint and row['sourceEndpoint']<=endpoint
        assert self.removal_cursor<=row['pruneCount']<=len(self.removals)
        while self.removal_cursor<row['pruneCount']:
            r=self.removals[self.removal_cursor];key=(r['generation'],r['index'])
            assert key not in self.deleted and key in self.candidates
            p=self.proofs[r['proof']];candidate=self.candidates[key]
            assert candidate['proofSteps'][0]['early']==r['proof'] and candidate['globalLogWeight'] is None
            part=candidate['source'];ref.same_state(p,part['fen'],part['repetitions'],part['depth'])
            assert p['required']<=candidate['targetDepth'];close(r['mass'],part['mass'])
            self.deleted[key]=True;self.removal_mass[r['generation']]+=r['mass'];self.removal_cursor+=1
        g=row['sourceGeneration'];key=(g,row['origin']);assert key not in self.deleted
        if g not in self.bases:self.bases[g]=row['sourceBaseUpper']
        close(self.bases[g],row['sourceBaseUpper'])
        close(row['upper'],row['sourceBaseUpper']-self.removal_mass[g])
        assert 0<row['source']['mass']<=row['upper']*(1+1e-9)
        assert self.last_proof_count<=row['proofCount']<=len(self.proofs)
        self.last_proof_count=row['proofCount']
        for step in row['proofSteps']:
            ids=([step['early']] if step['early'] is not None else [])+[v for _,v in step['excluded']]
            for pid in ids:assert pid<row['proofCount'] and self.proofs[pid]['required']<=endpoint
        if row['proofSteps'] and row['proofSteps'][0]['early'] is not None:
            self.candidates[key]=row

    def replay(self,row,endpoint):
        if self.enabled:trace(row,self.case,endpoint,self.odds,self.head,self.cache,self.proofs)
        else:ordinary_trace(row,self.case,endpoint,self.odds,self.head,self.cache)
        self.paths+=1
        if len(self.cache)>50000:self.cache.clear()

    def finish(self):
        # A final acknowledged zero can be the last record before a deadline.
        while self.removal_cursor<len(self.removals):
            r=self.removals[self.removal_cursor];key=(r['generation'],r['index'])
            assert key not in self.deleted and key in self.candidates
            row=self.candidates[key];p=self.proofs[r['proof']];part=row['source']
            assert row['proofSteps'][0]['early']==r['proof'] and row['globalLogWeight'] is None
            ref.same_state(p,part['fen'],part['repetitions'],part['depth'])
            assert p['required']<=row['targetDepth'];close(r['mass'],part['mass'])
            self.deleted[key]=True;self.removal_cursor+=1
        return dict(proofs=len(self.proofs),removals=len(self.removals),sourceRows=self.seen,replayedSources=self.paths)

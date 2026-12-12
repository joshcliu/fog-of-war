"""Proof and importance verification using independent Python chess rules."""
import math
from benchmarks.frontier_bridge.reference import choices as rule_choices


def choices(fen,reps,event,side,model,odds,head,remaining=None,cache=None):
    # A cache is local to one case/prior and its frozen model parameters. It
    # memoizes Python-rule results only; proof exclusions are applied afterward.
    key=(fen,reps,event['view'],event['own'],event['continued'],side,model,
         None if remaining is None else tuple(remaining))
    if cache is None:return rule_choices(fen,reps,event,side,model,odds,head,remaining)
    if key not in cache:cache[key]=rule_choices(fen,reps,event,side,model,odds,head,remaining)
    return cache[key]


def close(a,b):
    assert math.isclose(a,b,rel_tol=1e-9,abs_tol=1e-12),(a,b)


def same_state(proof,fen,reps,depth):
    assert (proof['fen'],proof['repetitions'],proof['depth'])==(fen,reps,depth)


def audit_proofs(proofs,case,model,odds,head,cache=None):
    for i,p in enumerate(proofs):
        d=p['depth'];assert p['id']==i and d<p['required']<=len(case['events'])
        options,_=choices(p['fen'],p['repetitions'],case['events'][d],case['side'],model,odds,head,cache=cache)
        children=dict(p['children']);assert len(children)==len(p['children']) and children.keys()==options.keys()
        required=d+1
        for action,(fen,reps,_) in options.items():
            child_id=children[action];assert 0<=child_id<i
            child=proofs[child_id];same_state(child,fen,reps,d+1)
            required=max(required,child['required'])
        assert p['required']==required
    return len(proofs)


def audit_removals(removals,snapshots,proofs):
    seen=set()
    for r in removals:
        stamp,index=r['generation'],r['index'];assert (stamp,index) not in seen;seen.add((stamp,index))
        snap=snapshots[stamp];part=snap['parts'][index];proof=proofs[r['proof']]
        same_state(proof,part['fen'],part['repetitions'],part['depth'])
        assert proof['required']<=snap['endpoint'];close(r['mass'],part['mass'])


def verify(row,snapshots,proofs,removals,case,model,odds,head,cache=None):
    snap=snapshots[row['sourceGeneration']];parts=snap['parts'];part=parts[row['origin']]
    assert part==row['source'] and snap['endpoint']==row['sourceEndpoint']
    close(snap['logEvidence'],row['sourceLogEvidence'])
    deleted={r['index'] for r in removals[:row['pruneCount']] if r['generation']==row['sourceGeneration']}
    assert row['origin'] not in deleted
    upper=math.fsum(p['mass'] for i,p in enumerate(parts) if i not in deleted)
    close(row['upper'],upper);close(row['sourceBaseUpper'],math.fsum(p['mass'] for p in parts))
    assert row['proofCount']<=len(proofs)
    depth=part['depth'];fen=part['fen'];reps=part['repetitions'];factors=[];used=0;zero=False
    logw=row['sourceLogEvidence']+math.log(upper)
    assert len(row['proofSteps'])==len(row['factors'])
    for step in row['proofSteps']:
        assert step['depth']==depth and depth<row['targetDepth']<=len(case['events'])
        if step['early'] is not None:
            assert not step['excluded'];p=proofs[step['early']];same_state(p,fen,reps,depth)
            assert p['required']<=row['targetDepth'] and p['id']<row['proofCount'];z=0.
        else:
            remaining=part['remaining'] if used==0 and part['kind']==2 else None
            options,z=choices(fen,reps,case['events'][depth],case['side'],model,odds,head,remaining,cache)
            exclusions=dict(step['excluded']);assert len(exclusions)==len(step['excluded'])
            for action,pid in exclusions.items():
                assert action in options and pid<row['proofCount'];p=proofs[pid]
                f,r,_=options[action];same_state(p,f,r,depth+1);assert p['required']<=row['targetDepth']
            options={a:v for a,v in options.items() if a not in exclusions};z=math.fsum(v[2] for v in options.values())
        factors.append(z)
        if not z:zero=True;break
        action=row['actions'][used];assert action in options
        fen,reps,_=options[action];depth+=1;used+=1;logw+=math.log(z)
    assert len(factors)==len(row['factors']) and used==len(row['actions'])
    assert (row['fen'],row['repetitions'],row['depth'])==(fen,reps,depth)
    for a,b in zip(factors,row['factors']):close(a,b)
    if zero:assert row['globalLogWeight'] is None and row['weight']==0;weight=0.
    else:
        assert depth==row['targetDepth'];close(row['globalLogWeight'],logw)
        close(row['weight'],upper*math.prod(factors));weight=math.exp(logw)
    return (fen,reps),weight

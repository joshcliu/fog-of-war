"""Private action inputs; no branch outcomes, true board, IDs or seeds."""
import math
from benchmarks.public_policy.private_stream import Stream

ALLOWED={'private','actions','search'}

def extract(parent):
    side=parent['side'];stream=Stream(side);feature=None
    for i,frame in enumerate(parent['frames']):
        feature=stream.observe(frame[side],180.)
        if feature is not None and i<len(parent['frames'])-1:
            stream.record(parent['frames'][i+1]['move'])
    assert feature and feature['legal']==parent['reply']['state']['legal']
    f=parent['reply']['fixed'];policy=f['policy']
    entropy=-sum(p*math.log(p) for p in policy.values() if p>0)/math.log(max(2,len(policy)))
    # Each action is encoded identically. No original/alternative indicator.
    search=[]
    for move in parent['actions']:
        probability=policy[move];value=f['values'][move]
        row=[value,probability,math.sqrt(probability),f['value'],max(policy.values()),entropy,
             math.log1p(parent['reply']['state']['worlds'])/math.log(262145),feature['ply']/256.,
             len(f['roots'])/32.,float(parent['reply']['state']['complete']),
             float(parent['reply']['row']['truncated']),
             value-f['value']]
        assert len(row)==12 and all(math.isfinite(x) for x in row);search.append(row)
    result=dict(private=feature,actions=parent['actions'],search=search)
    assert set(result)==ALLOWED;return result

def privacy_contract(parent):
    from copy import deepcopy
    original=extract(parent);changed=deepcopy(parent);side=parent['side'];other='black' if side=='white' else 'white'
    for i,frame in enumerate(changed['frames']):
        frame['board']='?'*64;frame[other]='?'*64
        # Frame i contains the previous mover's action. Never replace ours.
        if i and ((i-1)%2==0)!=(side=='white'):frame['move']='a1a8'
    changed['seeds']=[0,0];changed['index']=-1
    assert extract(changed)==original
    return dict(passed=True,refereeAndOpponentActionsIgnored=True)
